"""Offline, free (local model): the app's regulation retrieval (regulations_tool.search + ambiguity readings) on
the dev set of coverage-audit misses and on the labelled regulation sets (real, holdout, vague, vague_holdout).
Arguments module.NAME=value patch a constant first (module: search, retrieval or hybrid), e.g.
search.OFFICIAL_MINIMUM=4; tag=<name> names the output in reports/eval_runs/.

The dev set evals/regulations/coverage_retrieval_dev.json holds the 62 questions of the 2026-11-25 coverage audit
whose answer was in input/ but not retrieved, labelled with the source id and the section headings of the file the
judge named (read from git at adef7e3). A Ban Đào tạo procedures part counts by its "TT n–m" rows. The dev2 set
coverage_retrieval_dev2.json holds the 54 misses of the second audit that day (reports/corpus_gap_audit_2026-11-25b.md),
labelled by the one file the judge named. Settings come from the environment too, e.g. REGULATIONS_EMBEDDING_RRF_K=20.

    .venv\\Scripts\\python.exe -X utf8 -m scripts.archive.eval_retrieval_dev [module.NAME=value ...] [tag=name]
"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.skill_runtime.student_qa.regulations import search as search_mod, retrieval as retrieval_mod
for arg in [a for a in sys.argv[1:] if not a.startswith("tag=")]:
    name, value = arg.split('=', 1)
    mod, attr = name.split('.')
    import app.skill_runtime.student_qa.regulations.hybrid_retrieval as hybrid_mod
    setattr({'search': search_mod, 'retrieval': retrieval_mod, 'hybrid': hybrid_mod}[mod], attr, eval(value))
from app.core.chat.api import service
from app.schemas import RetrievalMode
from app.contracts.regulations import RegulationSearchInput
from app.skill_runtime.student_qa import ambiguity
from scripts.source_refs import recall, reference

S = Path(__file__).resolve().parents[2] / 'reports' / 'eval_runs'
S.mkdir(parents=True, exist_ok=True)
DEV = Path(__file__).resolve().parents[2] / 'evals' / 'regulations' / 'coverage_retrieval_dev.json'
service.warm()
FILE = re.compile(r"^kb_[^_].*?__(.+?)_\d{2,}\.md$")


def run(q):
    searched = service.regulations_tool.search(RegulationSearchInput(query=q, mode=RetrievalMode.LINEAR))
    found = ambiguity.readings(q)
    if found and searched.retrieval.linear:
        searched = service._with_readings(searched, found)
    return searched


def norm(h):
    return re.sub(r"\s*\(tiếp[^)]*\)", "", h).split(" — ")[0].strip()


dev = json.loads(DEV.read_text(encoding='utf-8'))
dev_hits, misses = 0, []
for case in dev:
    heads = {norm(h) for h in case['headings']}
    ok = False
    for c in run(case['question']).citations:
        m = FILE.match(c.source)
        if m and m.group(1) == case['sid']:
            sec = norm(c.section or '')
            tt = lambda h: re.findall(r"TT (\d+)\.?–(\d+)", h)
            same_rows = bool(tt(c.section or '')) and any(tt(c.section or '') == tt(h) for h in case['headings'])
            if case['sid'] == 'thamkhao' or same_rows or sec in heads or any(sec and h and (sec.startswith(h) or h.startswith(sec)) for h in heads):
                ok = True; break
    dev_hits += ok
    if not ok: misses.append(case['id'])
out = {'dev': f"{dev_hits}/{len(dev)}"}
# dev2: the 54 misses of the second 2026-11-25 audit, labelled by the file the judge named (any part of it counts)
dev2 = json.loads((DEV.parent / 'coverage_retrieval_dev2.json').read_text(encoding='utf-8'))
dev2_missed = [c['id'] for c in dev2 if c['file'] not in {x.source for x in run(c['question']).citations}]
out['dev2'] = f"{len(dev2) - len(dev2_missed)}/{len(dev2)}"
out['dev2_missed'] = dev2_missed
R = Path(__file__).resolve().parents[2] / 'evals' / 'regulations'
for name in ('real', 'holdout', 'vague', 'vague_holdout'):
    cases = [c for c in (json.loads(l) for l in (R / f'{name}.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()) if c.get('acceptable_sources')]
    hits, missed = 0, []
    for c in cases:
        refs = []
        for x in run(c["question"]).citations:
            m = FILE.match(x.source)
            sid = m.group(1) if m else x.source
            # archive notes name their note id in the passage; official files carry the source id in the file name
            refs.append(reference(x.source, x.section, x.excerpt) if sid == "thamkhao" or not m
                        else {"source_id": sid, "section": x.section})
        ok = (recall(c['acceptable_sources'], refs) or 0) > 0
        hits += ok
        if not ok: missed.append(c['question'])
    out[name] = f"{hits}/{len(cases)}"
    out[name + '_missed'] = missed
tag = (sys.argv[1:] and sys.argv[-1].startswith('tag=') and sys.argv.pop()[4:]) or 'last'
print({k: v for k, v in out.items() if not k.endswith('_missed')})
(S / f'retrieval_dev_{tag}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
(S / 'retrieval_dev_misses.json').write_text(json.dumps(misses), encoding='utf-8')
