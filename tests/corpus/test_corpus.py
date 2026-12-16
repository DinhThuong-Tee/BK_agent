import hashlib
import json
import os
from pathlib import Path
import re
import unittest

import yaml

from scripts.rebuild_input import ROOT, ARCHIVE, sections, exclusion, token_chunk_count
from scripts.corpus_builder_v4 import render_group, split_content
from app.skill_runtime.student_qa.indexing.indexing_quality import validate_records, validate_relation_labels, ExtractionQualityError


class CorpusStructureTests(unittest.TestCase):
    def test_heading_ancestry_preserves_scope(self):
        items = sections("# Quy chế 2025\n## Chương trình A\n### Điểm\nGPA >= 3\n## Chương trình B\nGPA >= 2")
        self.assertEqual(items[0].heading, "Quy chế 2025 / Chương trình A / Điểm")
        self.assertEqual(items[1].heading, "Quy chế 2025 / Chương trình B")

    def test_slash_inside_document_title_is_not_a_heading_boundary(self):
        item = sections("# Đồ án / Khóa luận\n## Học phần IT4995\nĐiều kiện riêng")[0]
        self.assertEqual(item.root_title, "Đồ án / Khóa luận")
        self.assertEqual(item.local_heading, "Học phần IT4995")

    def test_token_window_counts_at_boundaries(self):
        self.assertEqual([token_chunk_count(n, 700, 100) for n in (100, 700, 701, 1300, 1301)],
                         [1, 1, 2, 2, 3])

    def test_published_input_matches_manifest(self):
        manifest = json.loads((ROOT / "reports/input_rebuild_manifest.json").read_text(encoding="utf-8"))
        files = {p.name: p for p in (ROOT / "input").glob("*.md")}
        self.assertEqual(set(files), set(manifest["files"]))
        for name, path in files.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest["files"][name]["sha256"])

    # split_content / render_group are what scripts/corpus_builder_v4.py uses to chunk input/ (review F030).
    def test_table_splitting_repeats_headers_and_keeps_rows(self):
        rows = [f"| IT{i:04} | Môn thứ {i} có điều kiện riêng |" for i in range(8)]
        header = "| Mã | Nội dung |\n|---|---|"
        pieces = split_content(header + "\n" + "\n".join(rows), 130, list)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(piece.startswith(header) for piece in pieces))
        for row in rows:
            self.assertEqual(sum(piece.count(row) for piece in pieces), 1)
            self.assertTrue(all(len(piece) <= 130 for piece in pieces))

    def test_split_table_rows_share_one_header_per_piece(self):
        rows = [f"| IT{i:04} | Môn thứ {i} |" for i in range(8)]
        header = "| Mã | Nội dung |\n|---|---|"
        body = "Đoạn mở đầu dài " + "chữ " * 30 + "\n\n" + header + "\n" + "\n".join(rows)
        pieces = split_content(body, 150, list)
        self.assertGreater(len(pieces), 1)
        for piece in pieces:
            self.assertLessEqual(piece.count(header), 1)
            self.assertLessEqual(len(piece), 150)
        self.assertEqual(sum(piece.count(header) for piece in pieces), sum(1 for p in pieces if "| IT" in p))
        for row in rows:
            self.assertEqual(sum(piece.count(row) for piece in pieces), 1)

    def test_prose_splits_on_sentences_in_order_and_never_inside_a_word(self):
        body = "FIRST.\n\n" + " ".join(f"Câu số {i} nói một điều." for i in range(30)) + "\n\nLAST."
        pieces = split_content(body, 80, list)
        self.assertTrue(pieces[0].startswith("FIRST"))
        self.assertTrue(pieces[-1].endswith("LAST."))
        self.assertTrue(all(len(piece) <= 80 for piece in pieces))
        self.assertEqual(re.sub(r"\s+", "", "".join(pieces)), re.sub(r"\s+", "", body))
        with self.assertRaisesRegex(ValueError, "Single sentence"):
            split_content("word " * 50, 40, list)

    def test_bundle_budget_heading_and_source_context_in_every_part(self):
        context = "> Nguồn: S001; THAM_KHAO.\n\n"
        units = [{"heading": "Mục A", "context": context, "body": "\n\n".join(f"{i}. Nội dung khoản {i}." * 6 for i in range(1, 40))}]
        documents = render_group("Chủ đề", units, 900, list)
        self.assertGreater(len(documents), 1)
        for doc in documents:
            self.assertLessEqual(len(doc), 900)
            self.assertTrue(doc.startswith("# HUST — Chủ đề"))
            self.assertIn("## Mục A", doc)
            self.assertIn("Nguồn: S001", doc)
        self.assertIn("(tiếp — khoản", documents[1])

    def test_unverified_estimates_and_room102_are_not_silently_promoted(self):
        self.assertEqual(exclusion("quy_dinh_hoc_phi", "Mức học phí theo chương trình", "ước tính")[0], "review")
        self.assertEqual(exclusion("thu_vien_ta_quang_buu", "Tầng 1 / P.102", "30 ngày")[0], "review")
        self.assertEqual(exclusion("anything", "Học bổng", "179/2026/NĐ-CP")[0], "review")

    def test_archive_hashes_and_every_original_source_are_accounted_for(self):
        hashes = json.loads((ARCHIVE / "sha256.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "reports/input_rebuild_manifest.json").read_text(encoding="utf-8"))
        registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
        referenced = {row["source_id"] for row in manifest["sections"]}
        for name, sha in hashes.items():
            self.assertEqual(hashlib.sha256((ARCHIVE / name).read_bytes()).hexdigest(), sha)
            ids = [sid for sid, value in registry.items() if Path(value["file"]).name == name]
            self.assertTrue(any(sid in referenced for sid in ids), name)

    def test_prepared_files_fit_exact_token_budget_and_have_known_sources(self):
        import tiktoken
        os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(ROOT / ".cache/tiktoken"))
        encode = tiktoken.get_encoding("o200k_base").encode
        manifest = json.loads((ROOT / "reports/input_rebuild_manifest.json").read_text(encoding="utf-8"))
        registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
        for name, info in manifest["files"].items():
            content = (ROOT / "input" / name).read_text(encoding="utf-8")  # the published files the manifest lists
            self.assertLessEqual(len(encode(content)), manifest["budget"])
            self.assertTrue(info["source_ids"])
            self.assertTrue(all(sid in registry for sid in info["source_ids"]))
            self.assertNotRegex(content, r"(?:IELTS|TOEIC)[^\n]*~\s*\d")
            # Unverified archive notes must not carry NĐ 179/2026 claims; a verified official source
            # (e.g. tb-xet-tuyen-tai-nang-k71-2026, which states the NĐ 179 amounts) may.
            if all(re.fullmatch(r"S\d+", sid) for sid in info["source_ids"]):
                self.assertNotIn("179/2026", content)


class SchemaTests(unittest.TestCase):
    def test_schema_matches_settings_and_prompt_placeholders(self):
        schema = json.loads((ROOT / "config/entity_schema.json").read_text(encoding="utf-8"))
        settings = yaml.safe_load((ROOT / "settings.yaml").read_text(encoding="utf-8"))
        self.assertEqual(set(schema["types"]), set(settings["extract_graph"]["entity_types"]))
        prompt = (ROOT / "prompts/extract_graph.txt").read_text(encoding="utf-8")
        for name in schema["types"]:
            self.assertIn(name, prompt)
        for name in schema["relations"]:
            self.assertIn(name, prompt)
        self.assertIn("EXTRACTION_RECORDS_V3", prompt.format(entity_types=",".join(schema["types"]), input_text="source"))

    def test_controlled_relationship_label(self):
        text = ('("entity"<|>HUST<|>ToChuc<|>Đại học)\n##\n'
                '("entity"<|>CTT-SIS<|>HeThong<|>Hệ thống)\n##\n'
                '("relationship"<|>HUST<|>CTT-SIS<|>[QUAN_LY] Quản lý hệ thống<|>8)\n##\n<|COMPLETE|>')
        validate_records(text, "stop", ["ToChuc", "HeThong"])
        validate_relation_labels(text, {"QUAN_LY"})
        with self.assertRaisesRegex(ExtractionQualityError, "unknown_relationship_label"):
            validate_relation_labels(text.replace("[QUAN_LY]", "[INVENTED]"), {"QUAN_LY"})


if __name__ == "__main__":
    unittest.main()
