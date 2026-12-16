from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.skill_runtime.student_qa.regulations.retrieval import HEADING, LinearGraphRetriever


ROOT = Path(__file__).resolve().parents[2]


class RetrievalChunkingTests(unittest.TestCase):
    def test_title_joins_next_content_and_keeps_child_section(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'rules.md'
            path.write_text('# HUST — Nội dung quy chế cần tra cứu\n\n'
                            '## Điều kiện\n\nSinh viên kiểm tra các điều kiện trong văn bản chính thức trước khi nộp đơn.\n',
                            encoding='utf-8')
            passages = LinearGraphRetriever._split_markdown(path)
        self.assertEqual(len(passages), 1)
        self.assertEqual(passages[0].section, 'Điều kiện')
        self.assertEqual(passages[0].id, 'rules:1:0')
        self.assertTrue(passages[0].text.startswith('# HUST — Nội dung quy chế cần tra cứu'))
        self.assertIn('Sinh viên kiểm tra', passages[0].text)

    def test_multiple_heading_only_blocks_join_next_substantive_block(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'rules.md'
            path.write_text('# Tiêu đề đầu\n\n# Tiêu đề tiếp\n\n'
                            '## Mục áp dụng\n\nNội dung đủ dài để trở thành đoạn tra cứu có nguồn và mục rõ ràng.\n',
                            encoding='utf-8')
            passages = LinearGraphRetriever._split_markdown(path)
        self.assertEqual(len(passages), 1)
        self.assertEqual(passages[0].section, 'Mục áp dụng')
        self.assertEqual(passages[0].id, 'rules:2:0')
        self.assertIn('# Tiêu đề đầu\n\n# Tiêu đề tiếp', passages[0].text)

    def test_no_heading_file_remains_searchable(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'rules.md'
            path.write_text('Nội dung quy chế không có heading nhưng đủ dài để lập chỉ mục và tra cứu.', encoding='utf-8')
            passages = LinearGraphRetriever._split_markdown(path)
        self.assertEqual(len(passages), 1)
        self.assertEqual(passages[0].section, 'rules')

    def test_title_only_file_has_no_passage(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'rules.md'
            path.write_text('# HUST — Đây là một tiêu đề đủ dài nhưng không có nội dung.\n', encoding='utf-8')
            self.assertEqual(LinearGraphRetriever._split_markdown(path), [])

    def test_real_corpus_has_no_title_only_passages_and_bao_luu_top3_has_content(self):
        retriever = LinearGraphRetriever(ROOT / 'input')
        self.assertFalse(any(HEADING.fullmatch(item.text) for item in retriever.passages))
        for question in ('Điều kiện và thủ tục xin bảo lưu kết quả học tập là gì?',
                         'Bảo lưu, tiếp nhận trở lại và thôi học khác nhau thế nào?'):
            results = retriever.search(question, 3)
            self.assertEqual(len(results), 3)
            self.assertTrue(all(not HEADING.fullmatch(item.passage.text) for item in results))
            self.assertTrue(all('\n' in item.passage.text for item in results))


if __name__ == '__main__':
    unittest.main()
