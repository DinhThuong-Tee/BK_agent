import unittest

from app.skill_runtime.student_qa.indexing.full_index_quality import unknown_relation_labels

LABELS = {"QUY_DINH", "YEU_CAU"}


class RelationLabelGateTests(unittest.TestCase):
    def test_leading_and_merged_sentence_labels_are_checked(self):
        self.assertEqual(unknown_relation_labels("[QUY_DINH] a. [YEU_CAU] b", LABELS), set())
        self.assertEqual(unknown_relation_labels("[BAD_LABEL] a", LABELS), {"BAD_LABEL"})
        self.assertEqual(unknown_relation_labels("[QUY_DINH] a.\n[BAD] b", LABELS), {"BAD"})

    def test_mid_sentence_source_label_is_not_a_relation_label(self):
        self.assertEqual(unknown_relation_labels("[QUY_DINH] Hạng mục [TOEIC] gắn với cập nhật điểm", LABELS), set())


if __name__ == "__main__":
    unittest.main()
