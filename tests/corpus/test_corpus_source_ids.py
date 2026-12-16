import unittest
from pathlib import Path

from scripts.corpus_builder_v4 import validate


class SourceIdValidationTests(unittest.TestCase):
    def setUp(self):
        self.topics = {"01_quy_che": {}}
        self.meta = {
            "source_id": "qd5445-2025", "topic": "01_quy_che", "title": "Quy chế đào tạo",
            "doc_type": "quy_che", "decision_number": "5445/QĐ-ĐHBK",
            "issued_on": "2025-05-28", "effective_from": "HK1 2025-2026",
            "supersedes": [], "validity": "hien_hanh",
            "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
            "source_url": "https://ctt.hust.edu.vn/example.pdf", "linked_from": None,
            "retrieved_on": "2026-11-14", "verification": "toan_van_pdf",
        }

    def test_missing_and_reserved_source_ids_fail(self):
        absent = dict(self.meta)
        del absent["source_id"]
        with self.assertRaisesRegex(ValueError, "missing frontmatter: source_id"):
            validate(absent, Path("example.md"), self.topics)
        reserved = dict(self.meta, source_id="S079")
        with self.assertRaisesRegex(ValueError, "reserved source_id"):
            validate(reserved, Path("example.md"), self.topics)

    def test_external_link_requires_hust_parent_page(self):
        external = dict(self.meta, source_url="https://drive.google.com/example")
        with self.assertRaisesRegex(ValueError, "linked_from"):
            validate(external, Path("example.md"), self.topics)

    def test_outside_reference_needs_tk_id_and_publisher_but_no_hust_parent(self):
        outside = dict(self.meta, source_id="tk-ktx-gia-phong-2026", doc_type="huong_dan", decision_number=None,
                       validity="chua_xac_nhan_hieu_luc", verification="nguon_ngoai",
                       source_url="https://vnexpress.net/example", publisher="VnExpress")
        validate(outside, Path("example.md"), self.topics)
        with self.assertRaisesRegex(ValueError, "publisher"):
            validate({k: v for k, v in outside.items() if k != "publisher"}, Path("example.md"), self.topics)
        with self.assertRaisesRegex(ValueError, "tk- source ids"):
            validate(dict(outside, source_id="hd-ktx-gia-phong-2026"), Path("example.md"), self.topics)
        with self.assertRaisesRegex(ValueError, "tk- source ids"):
            validate(dict(self.meta, source_id="tk-quy-che-2025"), Path("example.md"), self.topics)

    def test_outside_reference_context_is_never_marked_checked(self):
        from scripts.corpus_builder_v4 import section_context
        from app.skill_runtime.student_qa.regulations.search import EXTERNAL_NAME, readable
        outside = dict(self.meta, source_id="tk-ktx-gia-phong-2026", title="Giá phòng KTX (báo)",
                       verification="nguon_ngoai", source_url="https://vnexpress.net/example", publisher="VnExpress")
        note, _ = section_context("Giá phòng", outside["source_id"], outside, "Nội dung.")
        self.assertNotIn("DA_DOI_CHIEU", note)
        self.assertIn("THAM_KHAO_NGOAI (VnExpress; truy cập 2026-11-14)", note)
        shown = readable(note)
        self.assertIn(f"Nguồn: {EXTERNAL_NAME}; nơi đăng: VnExpress; truy cập 2026-11-14.", shown)
        self.assertNotIn("tk-", shown)


if __name__ == "__main__":
    unittest.main()
