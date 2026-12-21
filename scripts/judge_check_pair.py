"""Two people grade the same blind sheet, then the LLM judges are compared with the grades both people settled on
(docs/thesis_revision_plan.md, B2). No model call anywhere, and no draft grades: the sheet starts empty.

make    Draw 40 different answerable questions at random and give each one answer: 18 of the app, 14 of GraphRAG local,
        8 of No-RAG (each group is a simple random sample; judge grades play no part). Writes <out>.html, the sheet for
        both graders, and <out>.key.json, which nobody opens before `score`.
agree   Reads <out>_A.txt and <out>_B.txt (saved from the sheet): agreement and kappa between the two people, before any
        discussion. Writes <out>_thongnhat.txt, where only the rows they graded differently are left to fill in. It
        never shows the method or a judge's grade.
score   Reads the completed <out>_thongnhat.txt: each judge against the settled grades.

Fixed before anyone graded: the main figures are the kappa between the two people and, for each judge, exact agreement
and kappa with the settled grades. Figures per method are descriptive (8-18 answers each), and the overall ones describe
this 18/14/8 mix. Rows whose very answer was on the first sheet (judge_check_20261202) are marked ``seen`` in the key;
`score` also reports the result without them.

    .venv\\Scripts\\python.exe -X utf8 scripts/judge_check_pair.py make --out evals/report/phieu_cham_b2
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_retrieval import percentile  # noqa: E402
from scripts.judge_check import kappa, read_grades  # noqa: E402

REPORT = ROOT / "evals/report/benchmark_answers_20261220_scope.json"
FIRST_SHEET = ROOT / "evals/report/judge_check_20261202.csv"
TEMPLATE = Path(__file__).with_name("judge_pair_sheet.html")
QUOTA = {"app": 18, "graph_local": 14, "norag": 8}
SEED = 20261222


def link(match: re.Match) -> str:
    """The link's text, with the site when it is one of the University's: some reference answers name the site."""
    text, site = match[1], match[2]
    return f"{text} ({site})" if site.endswith("hust.edu.vn") and site not in text else text


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\(https?://([^\s)/]+)[^\s)]*\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"<i>\1</i>", text).replace("`", "")


def render(markdown: str) -> str:
    """The Markdown the answers use, as HTML. A heading becomes a bold line: only GraphRAG's answers open with one, so
    showing it as a heading would name the method. Long link addresses are cut for the same reason (only the app links)."""
    out: list[str] = []
    kind = ""

    def switch(new: str) -> None:
        nonlocal kind
        if kind != new:
            out.extend([f"</{kind}>"] if kind else [])
            out.extend([f"<{new}>"] if new else [])
            kind = new

    for line in markdown.splitlines():
        text = line.strip()
        item = re.match(r"[-*•]\s+(.*)", text)
        if not text or re.fullmatch(r"-{3,}|\*{3,}|\|[\s:|-]+\|", text):
            if not text.startswith("|"):
                switch("")
        elif text.startswith("|"):
            switch("table")
            out.append("<tr>" + "".join(f"<td>{inline(cell.strip())}</td>" for cell in text.strip("|").split("|")) + "</tr>")
        elif item:
            switch("ul")
            out.append(f"<li{' class=\"deep\"' if line[:1].isspace() else ''}>{inline(item[1])}</li>")
        else:
            switch("")
            heading = re.match(r"#{1,6}\s+(.*)", text)
            out.append(f"<p><b>{inline(heading[1].replace('**', ''))}</b></p>" if heading
                       else f"<p>{inline(re.sub(r'^>\s?', '', text))}</p>")
    switch("")
    return "".join(out)


def draw(rows: list[dict], judges: list[str], quota: dict[str, int], seed: int) -> list[dict]:
    """Different questions, one method each, shuffled. The judges' grades are copied into the key, never used."""
    pool = sorted((row for row in rows if not row["unanswerable"]), key=lambda row: (row["set"], row["id"]))
    rng = random.Random(seed)
    methods = [method for method, count in quota.items() for _ in range(count)]
    chosen = [{"set": row["set"], "id": row["id"], "method": method, "answer": row["answers"][method]["text"],
               "grades": {judge: row["judge"][judge][method]["correctness"] for judge in judges}}
              for row, method in zip(rng.sample(pool, len(methods)), methods)]
    rng.shuffle(chosen)
    return chosen


def make(report: Path, out: Path, seed: int) -> None:
    from scripts.benchmark_answers import load_cases

    page, key_file = out.with_suffix(".html"), out.with_suffix(".key.json")
    if page.exists() or key_file.exists():
        raise SystemExit(f"{page} exists; a sheet is never overwritten")
    data = json.loads(report.read_text(encoding="utf-8"))
    judges = data["judge_models"][:2]
    cases = {(case["set"], case["id"]): case for case in load_cases(["real", "holdout"])}
    with FIRST_SHEET.open(encoding="utf-8-sig", newline="") as handle:
        seen = {row["cau_tra_loi"].strip() for row in csv.DictReader(handle)}
    items = draw(data["cases"], judges, QUOTA, seed)
    shown = [{"stt": number, "question": cases[item["set"], item["id"]]["question"],
              "reference": cases[item["set"], item["id"]]["reference"], "answer": render(item["answer"])}
             for number, item in enumerate(items, 1)]
    sheet = hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode()).hexdigest()[:8]
    payload = json.dumps({"sheet": sheet, "name": out.name, "items": shown}, ensure_ascii=False).replace("</", "<\\/")
    page.write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", payload), encoding="utf-8")
    key = {"sheet": sheet, "seed": seed, "report": report.name, "judges": judges,
           "items": [{"stt": number, **{name: item[name] for name in ("set", "id", "method", "grades")},
                      "seen": item["answer"].strip() in seen} for number, item in enumerate(items, 1)]}
    key_file.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(items)} câu -> {page}; khóa (không mở trước khi chấm xong) {key_file}")


def load_grades(path: Path, sheet: str, total: int) -> dict[int, int]:
    """Every row graded, and saved from this very sheet."""
    head = path.read_text(encoding="utf-8-sig").splitlines()[0]
    if sheet not in head.split():
        raise SystemExit(f"{path.name}: không phải tệp điểm của phiếu {sheet}")
    grades = read_grades(path)
    missing = sorted(set(range(1, total + 1)) - set(grades))
    if missing:
        raise SystemExit(f"{path.name}: chưa có điểm ở câu {', '.join(map(str, missing))}")
    return grades


def compare(first: dict[int, int], second: dict[int, int], *, resamples: int = 2000, seed: int = SEED) -> dict:
    """second minus first is the bias. The interval of kappa is a percentile bootstrap over the rows."""
    pairs = [(first[number], second[number]) for number in sorted(first)]
    rng = random.Random(seed)
    values = sorted(kappa(rng.choices(pairs, k=len(pairs))) for _ in range(resamples))
    return {"n": len(pairs), "exact": sum(a == b for a, b in pairs) / len(pairs), "kappa": kappa(pairs),
            "kappa_ci95": [percentile(values, 0.025), percentile(values, 0.975)],
            "bias": sum(b - a for a, b in pairs) / len(pairs), "off_by_two": sum(abs(a - b) == 2 for a, b in pairs),
            "table": [[pairs.count((a, b)) for b in (0, 1, 2)] for a in (0, 1, 2)]}


def files(out: Path) -> dict[str, Path]:
    return {name: out.with_name(f"{out.name}_{name}.txt") for name in ("A", "B", "thongnhat")}


def agree(out: Path) -> dict:
    key = json.loads(out.with_suffix(".key.json").read_text(encoding="utf-8"))
    paths, total = files(out), len(key["items"])
    a, b = (load_grades(paths[name], key["sheet"], total) for name in ("A", "B"))
    if not paths["thongnhat"].exists():
        lines = [f"# phieu {key['sheet']} thong nhat: điền điểm hai người đã thống nhất vào các dòng còn trống"]
        lines += [f"{n}: {a[n]}" if a[n] == b[n] else f"{n}:   # A cho {a[n]}, B cho {b[n]}" for n in sorted(a)]
        paths["thongnhat"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {**compare(a, b), "differ": [n for n in sorted(a) if a[n] != b[n]]}


def score(out: Path) -> dict:
    key = json.loads(out.with_suffix(".key.json").read_text(encoding="utf-8"))
    paths, total = files(out), len(key["items"])
    a, b, settled = (load_grades(paths[name], key["sheet"], total) for name in ("A", "B", "thongnhat"))
    changed = [n for n in settled if a[n] == b[n] != settled[n]]
    if changed:
        raise SystemExit(f"Câu {changed}: hai người đã chấm giống nhau nhưng điểm thống nhất lại khác")
    items = key["items"]
    result = {"people": compare(a, b), "judges": {}, "settled_full": {
        method: [sum(settled[item["stt"]] == 2 for item in items if item["method"] == method),
                 sum(item["method"] == method for item in items)] for method in QUOTA}}
    for judge in key["judges"]:
        own = {item["stt"]: item["grades"][judge] for item in items}
        unseen = [item["stt"] for item in items if not item["seen"]]
        result["judges"][judge] = {
            **compare(settled, own),
            "exact_by_method": {method: [sum(own[item["stt"]] == settled[item["stt"]] for item in items
                                             if item["method"] == method), result["settled_full"][method][1]]
                                for method in QUOTA},
            "without_seen": compare({n: settled[n] for n in unseen}, {n: own[n] for n in unseen})}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("make", "agree", "score"):
        command = commands.add_parser(name)
        command.add_argument("--out", type=Path, required=True, help="path without extension")
        if name == "make":
            command.add_argument("--report", type=Path, default=REPORT)
            command.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.command == "make":
        make(args.report, args.out, args.seed)
    else:
        print(json.dumps((agree if args.command == "agree" else score)(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
