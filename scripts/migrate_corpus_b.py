"""One-time migration of the reviewed corpus to stable source IDs.

Run on the Prompt A snapshot. This script does not download sources or touch
the immutable archive. The old-to-new file map is written to reports/.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

import yaml

from scripts.rebuild_input import ROOT, ARCHIVE, frontmatter, sections

SOURCE_BY_STEM = {
    "dang_ky_20262": "tb-dangky-20262",
    "datn_soict": "hd-datn-soict-2025",
    "hoc_phi_20261": "tb-hocphi-20261",
    "lcht2025_14_ky_luat": "qd12333-2025",
    "ngoai_ngu_2026": "hd-ngoaingu-2026",
    "thu_vien_111": "hd-thuvien-2026",
    "zz_ngoai_ngu_k70_qd10728": "qd10728-2025",
    "zz_z_hoc_phi_2026_qd12006": "qd12006-2026",
    "zz_zz_kscs_qd7737": "qd7737-2024",
}
TITLES = {
    "qd5445-2025": ("Quy chế đào tạo 2025", "quy_che", "hien_hanh"),
    "qd12333-2025": ("Quy định liêm chính học thuật", "quy_dinh", "hien_hanh"),
    "qd10728-2025": ("Quy định ngoại ngữ từ K70", "quy_dinh", "khoa_cu"),
    "qd12006-2026": ("Mức học phí năm học 2026–2027", "quyet_dinh", "hien_hanh"),
    "qd7737-2024": ("Đào tạo kỹ sư chuyên sâu", "quy_dinh", "chua_xac_nhan_hieu_luc"),
    "tb-dangky-20262": ("Đăng ký kế hoạch học tập kỳ 20262", "thong_bao", "khoa_cu"),
    "hd-datn-soict-2025": ("Điều kiện đăng ký đồ án tốt nghiệp SoICT", "huong_dan", "chua_xac_nhan_hieu_luc"),
    "tb-hocphi-20261": ("Học phí học kỳ 20261", "thong_bao", "hien_hanh"),
    "hd-ngoaingu-2026": ("Danh mục chuẩn ngoại ngữ", "huong_dan", "hien_hanh"),
    "hd-thuvien-2026": ("Hướng dẫn thư viện Tạ Quang Bửu", "huong_dan", "chua_xac_nhan_hieu_luc"),
}
ISSUED = {"qd5445-2025": "2025-05-28", "qd10728-2025": "2025-09-26", "qd7737-2024": "2024-07-29"}
PDF_DIRS = {
    "qcdt_2025_5445": "qd5445-2025", "lcht_2025": "qd12333-2025",
    "ngoai_ngu_k70": "qd10728-2025", "ngoai_ngu_k71": "ngoai-ngu-k71-chua-so",
    "hoc_phi_2026_12006": "qd12006-2026", "kscs_7737": "qd7737-2024",
    "hbkkht_2022": "qd3258-2022",
}


def article_level(number: int) -> list[str]:
    if 21 <= number <= 26:
        return ["kscs"]
    if 27 <= number <= 36:
        return ["thac_si"]
    if 37 <= number <= 46:
        return ["tien_si"]
    if number in {1, 2, 3, 4, 5, 6, 7, 9, 11, 47, 48}:
        return ["dai_hoc", "kscs", "thac_si", "tien_si"]
    return ["dai_hoc"]


def _snapshot_linked_from(source_id: str) -> str | None:
    path = ROOT / "data/corpus_sources" / source_id / "meta.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig")).get("linked_from")


def metadata(source_id: str, old: dict, topic: str) -> dict:
    title, doc_type, validity = TITLES[source_id]
    level = (["dai_hoc", "kscs", "thac_si", "tien_si"] if source_id in {"qd5445-2025", "qd12333-2025"}
             else ["kscs"] if source_id == "qd7737-2024" else ["dai_hoc"])
    if source_id == "qd12006-2026" and topic == "33_sau_dai_hoc":
        level = ["thac_si", "tien_si"]
    cohorts = "K70 trở đi" if source_id == "qd10728-2025" else None
    if source_id == "tb-dangky-20262":
        cohorts = "K70 trở về trước; K71 không cần đăng ký trong đợt này"
    return {
        "source_id": source_id, "topic": topic, "title": title, "doc_type": doc_type,
        "decision_number": old.get("decision_number"), "issued_on": ISSUED.get(source_id),
        "effective_from": "HK1 2025-2026" if source_id == "qd5445-2025" else None,
        "supersedes": ["4600/QĐ-ĐHBK (2023)"] if source_id == "qd5445-2025" else [],
        "validity": validity,
        "applies_to": {"level": level, "cohorts": cohorts,
                       "programs": ("sau đại học" if source_id == "qd12006-2026" and topic == "33_sau_dai_hoc"
                                    else "đại học chính quy, đào tạo thường xuyên và kỹ sư chuyên sâu"
                                    if source_id == "qd12006-2026" else None)},
        # A PDF moved off ctt.hust.edu.vn (closed 2026-12) is served from Google Storage and named by the
        # e.hust.edu.vn page that links it: the snapshot's meta.json keeps that page.
        "source_url": old["source_url"], "linked_from": _snapshot_linked_from(source_id),
        "retrieved_on": old.get("checked_on"),
        "verification": ("bang_tu_anh" if source_id == "qd12006-2026" else
                         "toan_van_pdf" if old.get("status") == "verified_pdf" else "trang_web"),
        "scope": old.get("scope"),
    }


def convert_generated_pdf(source_id: str, paths: list[Path]) -> None:
    """Convert a legacy extractor's temporary output to reviewed v4 files."""
    from scripts.corpus_builder_v4 import normalize_pdf_lines

    updates = ROOT / "data/corpus_updates"
    grouped: dict[str, list[str]] = {}
    meta_by_topic: dict[str, dict] = {}
    for path in paths:
        old, text = frontmatter(path.read_text(encoding="utf-8"))
        for section in sections(text):
            heading, body = section.local_heading, section.body
            topic = old["topic"]
            if source_id == "qd5445-2025":
                number = int(re.search(r"Điều (\d+)", heading).group(1))
                if 27 <= number <= 46:
                    topic = "33_sau_dai_hoc"
                foot_match = re.search(r"\s+1 Quy chế đào tạo trình độ đại học", body) if number == 2 else None
                if foot_match and "ưu hóa" in body:
                    foot_start = foot_match.start()
                    continuation = re.search(r"\n+\s*ưu hóa", body[foot_start:])
                    assert continuation, "Missing Article 2 footnote continuation"
                    foot_end = foot_start + continuation.start()
                    footnotes = body[foot_start:foot_end].strip()
                    body = body[:foot_start] + " ưu hóa" + body[foot_start + continuation.end():] + "\n\n**Chú thích trong PDF:** " + footnotes
                body = f"<!-- applies_to: level={','.join(article_level(number))} -->\n\n{body}"
            if source_id == "qd12333-2025":
                number = int(re.search(r"Điều (\d+)", heading).group(1))
                wrapped = {5: "đào tạo", 7: "trong công bố công trình khoa học, công nghệ và đổi mới sáng tạo",
                           8: "chính học thuật", 9: "thuật"}.get(number)
                if wrapped and body.startswith(wrapped):
                    heading += " " + wrapped
                    body = body[len(wrapped):].lstrip()
            if source_id == "qd7737-2024" and heading.startswith("Điều 1") and body.startswith("trình đào tạo"):
                body = body.replace("trình đào tạo và đối tượng tuyển sinh đối với chương trình đào tạo kỹ sư chuyên sâu\ncủa Đại học Bách khoa Hà Nội.\n\n", "", 1)
                heading = "Điều 1 — QĐ 7737/QĐ-ĐHBK: Ban hành Bộ tiêu chí về năng lực của người tốt nghiệp, khung chương trình đào tạo và đối tượng tuyển sinh đối với chương trình đào tạo kỹ sư chuyên sâu của Đại học Bách khoa Hà Nội"
            if source_id != "qd12006-2026":
                body = normalize_pdf_lines(body)
            grouped.setdefault(topic, []).append(f"## {heading}\n\n{body}")
            meta_by_topic[topic] = metadata(source_id, old, topic)
    for topic, articles in grouped.items():
        dest = updates / source_id / f"{source_id}__{topic}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        front = yaml.safe_dump(meta_by_topic[topic], allow_unicode=True, sort_keys=False)
        dest.write_text(f"---\n{front}---\n" + "\n\n".join(articles) + "\n", encoding="utf-8")
    for path in paths:
        path.unlink()


def main() -> None:
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    archive_map = {Path(value["file"]).name: {"source_id": sid, "retired": False}
                   for sid, value in registry.items() if Path(value["file"]).parent == ARCHIVE.relative_to(ROOT)}
    assert len(archive_map) == 60 and {v["source_id"] for v in archive_map.values()} == {f"S{i:03d}" for i in range(1, 61)}
    (ROOT / "config/source_ids.json").write_text(json.dumps(archive_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    updates = ROOT / "data/corpus_updates"
    paths = sorted(updates.glob("*.md"))
    assert len(paths) == 18
    changes = []
    grouped: dict[tuple[str, str], list[str]] = {}
    source_meta: dict[tuple[str, str], dict] = {}
    for path in paths:
        old, text = frontmatter(path.read_text(encoding="utf-8"))
        sid = "qd5445-2025" if path.stem.startswith("qd5445_") else SOURCE_BY_STEM[path.stem]
        for section in sections(text):
            topic = old["topic"]
            heading = section.local_heading
            if sid == "qd5445-2025":
                number = int(re.search(r"Điều (\d+)", heading).group(1))
                if 27 <= number <= 46:
                    topic = "33_sau_dai_hoc"
                section_text = f"## {heading}\n\n<!-- applies_to: level={','.join(article_level(number))} -->\n\n{section.body}"
            else:
                section_text = f"## {section.heading}\n\n{section.body}"
            grouped.setdefault((sid, topic), []).append(section_text)
            source_meta[(sid, topic)] = metadata(sid, old, topic)
        changes.append((str(path.relative_to(ROOT)), sid))
    for (sid, topic), articles in grouped.items():
        dest = updates / sid / f"{sid}__{topic}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        front = yaml.safe_dump(source_meta[(sid, topic)], allow_unicode=True, sort_keys=False)
        dest.write_text(f"---\n{front}---\n" + "\n\n".join(articles) + "\n", encoding="utf-8")
    for path in paths:
        path.unlink()
    sources = ROOT / "data/corpus_sources"
    for old_dir, new_dir in PDF_DIRS.items():
        source = sources / old_dir
        assert source.is_dir() and not (sources / new_dir).exists()
        source.rename(sources / new_dir)
        folder = sources / new_dir
        pdfs = list(folder.glob("*.pdf"))
        assert len(pdfs) == 1
        pdfs[0].rename(folder / "source.pdf")
        meta_path = folder / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["content_type"] = "application/pdf"
        meta["linked_from"] = None
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "reports/corpus_b_source_migration.json").write_text(
        json.dumps({"old_to_source_id": changes, "pdf_directories": PDF_DIRS}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
