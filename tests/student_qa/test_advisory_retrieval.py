from pathlib import Path
from unittest.mock import patch
import unittest

from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from app.schemas import RetrievalMode


ROOT = Path(__file__).resolve().parents[2]


class AdvisoryRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retriever = LinearGraphRetriever(ROOT / 'input')

    def test_leave_of_absence_returns_own_procedure_first(self):
        results = self.retriever.search('thủ tục bảo lưu như thế nào', 6)
        # Since 2026-11-25 the Ban Đào tạo procedures table names each procedure in its headings, so its official
        # "Xin nghỉ học dài hạn (bảo lưu)" row may come first; either way it is the leave procedure, not withdrawal.
        first = results[0].passage
        if '__thamkhao_' in first.source:
            self.assertIn('Bảo lưu', first.section)
            self.assertIn('Thủ tục', first.section)
            self.assertIn('Nộp đơn + minh chứng', first.text)
        else:
            self.assertIn('hd-thu-tuc-ban-dao-tao-2026', first.source)
            self.assertIn('Xin nghỉ học dài hạn (bảo lưu)', first.section)
        self.assertTrue(any('Nộp đơn + minh chứng' in item.passage.text for item in results))

    def test_followup_with_explicit_withdrawal_subject_returns_withdrawal(self):
        result = self.retriever.search('thế thủ tục thôi học như thế nào', 6)[0]
        self.assertIn('Thôi học / Thủ tục', result.passage.section)
        self.assertIn('thanh toán hết công nợ', result.passage.text)
        self.assertIn('Ban Công tác Sinh viên', result.passage.text)

    def test_graph_expansion_does_not_swamp_direct_evidence(self):
        query = 'thủ tục thôi học như thế nào'
        first = self.retriever.search(query, 6)[0].passage.id
        # Increasing the graph seed pool must preserve the direct procedure.
        self.assertEqual(self.retriever.search(query, 12)[0].passage.id, first)

    def test_answer_and_citation_use_the_same_actual_source(self):
        service = StudentAdvisoryService(AppSettings(input_dir=ROOT / 'input', graph_enabled=False))
        with patch.object(service, '_generate', return_value=('Kiểm thử', 'test')) as generate:
            response = service.answer('thế thủ tục thôi học như thế nào', RetrievalMode.LINEAR)
        context = generate.call_args.args[1]
        self.assertIn('thanh toán hết công nợ', context)
        self.assertIn('Thôi học / Thủ tục', response.citations[0].section)
        # The model is told a note is a reference summary, in words a student understands (no codes).
        self.assertIn('Tài liệu tổng hợp tham khảo (chưa đối chiếu với văn bản gốc của Trường)', context)
        self.assertNotIn('THAM_KHAO', context)
        self.assertNotRegex(context, r'Nguồn: S\d{3}')


if __name__ == '__main__':
    unittest.main()
