"""Import CTSV handbook article DocumentID 50 ("Hướng dẫn khám chữa bệnh tại Trung tâm Y tế Bách khoa Hà Nội"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-kham-benh-tram-y-te-2026")
