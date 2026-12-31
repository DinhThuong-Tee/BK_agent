"""Report old-to-new corpus file mappings using source ID and section heading."""

from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess

from scripts.archive.migrate_regulation_evals import ROOT, SNAPSHOT, old_registry, source_id


def section_refs(text: str, registry=None):
    headings = list(re.finditer(r"(?m)^## (.+)$", text))
    result = []
    for i, match in enumerate(headings):
        block = text[match.end():headings[i + 1].start() if i + 1 < len(headings) else len(text)]
        sid = re.search(r"Nguồn:\s*([A-Za-z0-9-]+)\s*;", block)
        if not sid:
            continue
        value = source_id(sid[1], registry) if registry else sid[1]
        heading = re.sub(r"\s*\(tiếp(?:\s*—[^)]*)?\)$", "", match[1].strip())
        result.append((value, heading))
    return result


def main():
    registry = old_registry()
    new_refs = defaultdict(set)
    for path in (ROOT / "input").glob("*.md"):
        for ref in section_refs(path.read_text(encoding="utf-8")):
            new_refs[ref].add(path.name)
    old_paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", SNAPSHOT, "input"], cwd=ROOT).decode().splitlines()
    rows, unresolved = [], []
    for old in old_paths:
        if not Path(old).name.startswith("kb_"):
            continue
        text = subprocess.check_output(["git", "show", f"{SNAPSHOT}:{old}"], cwd=ROOT).decode("utf-8")
        destinations = set()
        for sid, heading in section_refs(text, registry):
            hits = new_refs.get((sid, heading), set())
            if not hits:
                article = re.match(r"Điều (\d+)\b", heading)
                hits = {name for (new_sid, new_heading), names in new_refs.items()
                        if new_sid == sid and (new_heading.startswith(heading) or heading.startswith(new_heading)
                                               or new_heading.endswith(" / " + heading)
                                               or (article and re.match(r"Điều (\d+)\b", new_heading)
                                                   and re.match(r"Điều (\d+)\b", new_heading).group(1) == article.group(1)))
                        for name in names}
            if not hits:
                unresolved.append({"old_file": old, "source_id": sid, "section": heading})
            destinations.update(hits)
        rows.append((Path(old).name, sorted(destinations)))
    lines = ["# Ánh xạ file input trước/sau Prompt B", "",
             f"Snapshot: `{SNAPSHOT}`. Ánh xạ theo cặp `source_id` và heading; một file cũ có thể sang nhiều file mới.", "",
             "| File cũ | File mới chứa section tương ứng |", "|---|---|"]
    lines.extend(f"| `{old}` | {'<br>'.join('`'+name+'`' for name in new) if new else 'chưa ánh xạ'} |" for old, new in rows)
    lines += ["", f"- File cũ: **{len(rows)}**; file mới: **{len(list((ROOT / 'input').glob('*.md')))}**.",
              f"- Section chưa ánh xạ tự động: **{len(unresolved)}**.", ""]
    if unresolved:
        lines += ["## Chưa ánh xạ", "", "```json", json.dumps(unresolved, ensure_ascii=False, indent=2), "```", ""]
    (ROOT / "reports/corpus_file_rename.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Mapped {len(rows)} old files; unresolved sections {len(unresolved)}")


if __name__ == "__main__":
    main()
