import re
import unittest
from pathlib import Path

from scripts.rebuild_input import REVIEWED_NOTES, archive_note

ROOT = Path(__file__).resolve().parents[2]


class ArchiveNoteTests(unittest.TestCase):
    def test_note_only_for_reviewed_sections(self):
        stem, heading = next(iter(REVIEWED_NOTES))
        self.assertTrue(archive_note(stem, heading).startswith("\n\nGhi chú biên tập: "))
        self.assertEqual(archive_note(stem, heading + " khác"), "")

    def test_kept_procedures_that_say_c1_202a_carry_the_room_note(self):
        # Every input section still saying "C1-202A" for Ban Đào tạo must state the newer room.
        for path in sorted((ROOT / "input").glob("kb_05_bao_luu_thoi_hoc__thamkhao_*.md")):
            for section in re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]:
                if "C1-202A" in section:
                    self.assertIn("phòng 109 nhà C1", section, f"{path.name}: {section.splitlines()[0]}")


if __name__ == "__main__":
    unittest.main()
