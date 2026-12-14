"""Review findings on the corpus build and its helper scripts (F029, F028, F066, F067, F070, F071,
F072, F073, F095, F101, F111, F120, F121, F144). Offline; no index or model call."""

from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.corpus_builder_v4 import (dedupe_key, parse_scope_override, render_group, section_context,
                                       superseded_by, validate, write_outputs)
from scripts.rebuild_input import REVIEWED_NOTES, REVIEWED_SUPERSEDED, unused_reviews
from scripts.source_refs import hit, recall

META = {
    "source_id": "tb-hocphi-20261", "topic": "11_hoc_phi", "title": "Học phí học kỳ 20261",
    "doc_type": "thong_bao", "decision_number": None, "issued_on": None, "effective_from": None,
    "supersedes": [], "validity": "hien_hanh",
    "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
    "source_url": "https://ctt.hust.edu.vn/x", "linked_from": None,
    "retrieved_on": "2026-10-22", "verification": "trang_web",
}


class BuilderMetadataTests(unittest.TestCase):
    def test_expired_notice_is_labelled_against_the_build_date(self):  # F095
        meta = dict(META, expires_on="2026-10-25")
        before, _ = section_context("Tra cứu", "tb-hocphi-20261", meta, "x", today=date(2026, 10, 25))
        after, _ = section_context("Tra cứu", "tb-hocphi-20261", meta, "x", today=date(2026, 10, 26))
        self.assertIn("hiện hành; mốc cuối của thông báo: 25/10/2026", before)
        self.assertIn("ĐÃ HẾT HẠN (mốc cuối của thông báo: 25/10/2026)", after)
        self.assertNotIn("hiện hành", after)
        with self.assertRaisesRegex(ValueError, "expires_on must be an ISO date"):
            validate(dict(meta, expires_on="25/10/2026"), Path("x.md"), {"11_hoc_phi": {}})

    def test_replaced_source_says_so_in_every_chunk(self):  # F028
        older = dict(META, source_id="qd10728-2025", decision_number="10728/QĐ-ĐHBK", validity="khoa_cu")
        newer = dict(META, source_id="hd-ngoaingu-k71-2026",
                     supersedes=["10728/QĐ-ĐHBK ngày 26/09/2025 đối với sinh viên từ khóa 71 trở đi"])
        other = dict(META, source_id="qd1-2020", decision_number="1/QĐ-ĐHBK")  # "1/QĐ" is not inside "10728/QĐ"
        replaced = superseded_by({m["source_id"]: m for m in (older, newer, other)})
        self.assertEqual(list(replaced), ["qd10728-2025"])
        note, _ = section_context("Điều 7 — QĐ 10728/QĐ-ĐHBK: Hiệu lực", "qd10728-2025", older, "x",
                                  replaced_by=replaced["qd10728-2025"])
        self.assertIn("khóa cũ; hd-ngoaingu-k71-2026 thay thế 10728/QĐ-ĐHBK", note)
        self.assertIn("khóa: K70 (từ K71 thay bằng hd-ngoaingu-k71-2026)", note)
        self.assertNotIn("K70 trở đi", note)

    def test_qd10728_frontmatter_no_longer_says_k70_onwards(self):  # F028 data
        root = Path(__file__).resolve().parents[2]
        text = (root / "data/corpus_updates/qd10728-2025/qd10728-2025__09_ngoai_ngu.md").read_text(encoding="utf-8")
        self.assertNotIn("cohorts: K70 trở đi", text)

    def test_scope_override_is_parsed_explicitly(self):  # F121
        self.assertEqual(parse_scope_override("level=dai_hoc; cohorts=K71; K72; programs=Elitech", "f.md"),
                         {"level": "dai_hoc", "cohorts": "K71; K72", "programs": "Elitech"})
        with self.assertRaisesRegex(ValueError, r"f\.md: unknown applies_to key 'cohort'"):
            parse_scope_override("level=dai_hoc; cohort=K71", "f.md")
        with self.assertRaisesRegex(ValueError, "repeated"):
            parse_scope_override("cohorts=K71; cohorts=K72", "f.md")
        note, body = section_context("Mục", "tb-x-2026", META, "<!-- applies_to: cohorts=K71 trở đi -->\nNội dung")
        self.assertIn("Áp dụng: đại học; khóa: K71 trở đi", note)  # level falls back to the frontmatter
        self.assertEqual(body, "Nội dung")

    def test_linked_from_must_be_a_hust_page(self):  # F072
        topics = {"11_hoc_phi": {}}
        external = dict(META, source_url="https://drive.google.com/x")
        validate(dict(external, linked_from="https://ctsv.hust.edu.vn/so-tay-sv/68/x"), Path("x.md"), topics)
        for bad in ("anything", "http://ctsv.hust.edu.vn/x", "https://hust.edu.vn.evil.com/x", "https://evilhust.edu.vn/x"):
            with self.assertRaisesRegex(ValueError, "linked_from"):
                validate(dict(external, linked_from=bad), Path("x.md"), topics)

    def test_identical_bodies_under_different_headings_are_both_kept(self):  # F066
        body = "| Điểm | Tỉ trọng |\n|---|---|\n| QT | 0.4 |"
        self.assertNotEqual(dedupe_key("31", "s", "MI1111 Giải tích I", body), dedupe_key("31", "s", "MI1113 Giải tích I", body))
        self.assertEqual(dedupe_key("31", "s", "MI1111", body), dedupe_key("31", "s", "mi1111", body.replace("\n", "\n ")))


class RenderGroupNoteTests(unittest.TestCase):  # F067
    CONTEXT = "> Nguồn: hd-x-2026; DA_DOI_CHIEU.\n\n"

    def test_note_goes_with_every_part(self):
        body = "\n\n".join(f"Câu {i} nói một điều dài vừa phải." * 4 for i in range(30)) + "\n\nGhi chú biên tập: nguồn X."
        docs = render_group("T", [{"heading": "IT2030", "context": self.CONTEXT, "body": body}], 900, list)
        parts = [part for doc in docs for part in doc.split("## ")[1:]]
        self.assertGreater(len(parts), 1)
        self.assertTrue(all("Ghi chú biên tập: nguồn X." in part for part in parts))

    def test_note_too_long_to_repeat_fails_instead_of_being_dropped(self):
        body = "\n\n".join(f"Câu {i} nói một điều." * 4 for i in range(30)) + "\n\nGhi chú biên tập: " + "rất dài " * 90
        with self.assertRaisesRegex(ValueError, "Editorial note too long"):
            render_group("T", [{"heading": "IT2030", "context": self.CONTEXT, "body": body}], 900, list)


class ReviewedArchiveEntryTests(unittest.TestCase):  # F070
    def test_entries_that_match_no_section_are_reported(self):
        stem, prefix, _ = REVIEWED_SUPERSEDED[0]
        note_stem, note_heading = next(iter(REVIEWED_NOTES))
        sections = [(stem, prefix.rstrip("$") + " / con"), (note_stem, note_heading)]
        unused = unused_reviews(sections)
        self.assertNotIn(f"REVIEWED_SUPERSEDED {stem}: {prefix}", unused)
        self.assertNotIn(f"REVIEWED_NOTES {note_stem}: {note_heading}", unused)
        self.assertIn(f"REVIEWED_SUPERSEDED {REVIEWED_SUPERSEDED[1][0]}: {REVIEWED_SUPERSEDED[1][1]}", unused)

    def test_exact_entries_do_not_match_a_longer_heading(self):
        stem, prefix, _ = next(entry for entry in REVIEWED_SUPERSEDED if entry[1].endswith("$"))
        self.assertIn(f"REVIEWED_SUPERSEDED {stem}: {prefix}", unused_reviews([(stem, prefix[:-1] + " / con")]))


class DryRunOutputTests(unittest.TestCase):  # F029
    def test_outputs_go_under_the_given_folder_only(self):
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "data/input_prepared/_draft"
            write_outputs({"data/source_registry.json": "{}", "docs/input_guide.md": "x"}, draft)
            self.assertEqual((draft / "data/source_registry.json").read_text(encoding="utf-8"), "{}")
            self.assertEqual(sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()),
                             ["data/input_prepared/_draft/data/source_registry.json",
                              "data/input_prepared/_draft/docs/input_guide.md"])

    def test_build_writes_tracked_files_only_when_publishing(self):
        source = (Path(__file__).resolve().parents[2] / "scripts/corpus_builder_v4.py").read_text(encoding="utf-8")
        body = source.split("def build(", 1)[1]
        self.assertNotIn('(ROOT / "data/source_registry.json").write_text', body)
        self.assertEqual(body.count("write_outputs(outputs, ROOT)"), 1)
        self.assertLess(body.index("if publish:"), body.index("write_outputs(outputs, ROOT)"))


class SourceRefsTests(unittest.TestCase):  # F073
    def test_section_matches_whole_words(self):
        found = {"source_id": "qd5445-2025", "section": "Điều 20 — QĐ 5445/QĐ-ĐHBK: Học lại"}
        self.assertFalse(hit({"source_id": "qd5445-2025", "section": "Điều 2"}, found))
        self.assertTrue(hit({"source_id": "qd5445-2025", "section": "Điều 20"}, found))
        self.assertTrue(hit({"source_id": "qd5445-2025", "section": "học lại"}, found))

    def test_any_section_is_explicit(self):
        found = {"source_id": "hd-x-2026", "section": "Mục 1"}
        self.assertTrue(hit({"source_id": "hd-x-2026", "section": "", "any_section": True}, found))
        self.assertFalse(hit({"source_id": "hd-y-2026", "section": "", "any_section": True}, found))
        self.assertEqual(recall([{"source_id": "hd-x-2026", "section": "Mục 2"},
                                 {"source_id": "hd-x-2026", "section": "Mục 2", "any_section": True}], [found]), 0.5)


class VietnamesePdfTests(unittest.TestCase):
    def test_tone_on_any_consonant_is_reported(self):  # F071
        from scripts.importers._vn_pdf import repair_vietnamese
        self.assertEqual(repair_vietnamese("luyêṇ hôị")[0], "luyện hội")
        for text in ("anh ń", "xǹ", "ḿ", "ṇ"):
            with self.assertRaisesRegex(ValueError, "Detached tone marks"):
                repair_vietnamese(text)

    def test_vocabulary_excludes_input_and_the_source_itself(self):  # F101
        from scripts.importers._vn_pdf import corpus_vocabulary
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for relative, text in {"input/kb_a.md": "tựchữa", "data/input_archive/original_20261022/a.md": "gốc",
                                   "data/corpus_updates/hd-a-2026/hd-a-2026__x.md": "riêng",
                                   "data/corpus_updates/hd-b-2026/hd-b-2026__x.md": "khác"}.items():
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_text(text, encoding="utf-8")
            self.assertEqual(corpus_vocabulary("hd-a-2026", root), {"gốc", "khác"})


class AuditMatchingTests(unittest.TestCase):  # F120
    def test_numbers_and_sentences_match_whole(self):
        from scripts.audit_corpus_sources import number_in_source, sentence_in_source
        self.assertFalse(number_in_source("300", "học phí 3000 đồng; mức 1.300"))
        self.assertTrue(number_in_source("300", "mức 300."))
        self.assertTrue(number_in_source("1.300", "mức 1.300 đồng"))
        self.assertFalse(sentence_in_source("sinh viên được mi", "sinh viên được miễn giảm"))  # cut word
        prefix = "sinh viên đóng học phí theo số tín chỉ đăng ký trong học kỳ chính và học kỳ hè của năm học "
        self.assertFalse(sentence_in_source(prefix + "mức 300", prefix + "mức 3000"))  # beyond the first 80 chars
        self.assertTrue(sentence_in_source("sinh viên được miễn giảm", "x sinh viên được miễn giảm học phí"))


class FetchTests(unittest.TestCase):  # F111
    def test_refetch_keeps_raw_ocr_and_meta_matches_the_new_pdf(self):
        from scripts import fetch_hust_sources as fetch
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "extracted.txt").write_text(fetch.OCR_RAW + " Tesseract …\nold", encoding="utf-8")
            (directory / "meta.json").write_text(json.dumps({"sha256": "old", "notes": "kept"}), encoding="utf-8")
            (directory / "source.pdf").write_bytes(b"%PDF-old")
            staged = directory / "source.pdf.part"
            staged.write_bytes(b"%PDF-new")
            fetch.write_pdf_outputs("x", directory, staged, directory / "source.pdf", b"%PDF-new", ["t"], [],
                                    "https://ctt.hust.edu.vn/x.pdf", "https://ctt.hust.edu.vn/p", None)
            meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["sha256"], hashlib.sha256((directory / "source.pdf").read_bytes()).hexdigest())
            self.assertEqual((directory / "source.pdf").read_bytes(), b"%PDF-new")
            self.assertTrue((directory / "extracted.txt").read_text(encoding="utf-8").startswith(fetch.OCR_RAW))


class RepairReportTests(unittest.TestCase):  # F144
    def test_own_gate_errors_keep_their_message(self):
        from scripts.repair_index import RepairGateError, error_fields
        self.assertEqual(error_fields(RepairGateError("Graph quality gate failed")),
                         {"error_type": "RepairGateError", "error": "Graph quality gate failed"})
        self.assertEqual(error_fields(RuntimeError("https://api.example/?key=secret")), {"error_type": "RuntimeError"})


if __name__ == "__main__":
    unittest.main()
