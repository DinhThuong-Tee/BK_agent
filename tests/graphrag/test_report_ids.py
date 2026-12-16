import unittest

import pandas as pd

from app.skill_runtime.student_qa.indexing.full_index_quality import with_unique_report_ids


class ReportIdTests(unittest.TestCase):
    def test_same_report_text_in_parent_and_child_community_gets_distinct_ids(self):
        def finalize(reports, communities):
            frame = reports.copy()
            frame['id'] = 'same-hash'
            return frame
        reports = pd.DataFrame({'community': [2, 84], 'full_content': ['Quy chế CTSV', 'Quy chế CTSV']})
        out = with_unique_report_ids(finalize)(reports, None)
        self.assertEqual(out['id'].nunique(), 2)
        again = with_unique_report_ids(finalize)(reports, None)
        self.assertEqual(list(out['id']), list(again['id']))


if __name__ == '__main__':
    unittest.main()
