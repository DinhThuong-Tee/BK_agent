"""Import CTSV handbook article DocumentID 57 ("Hướng dẫn nhận và sử dụng tài khoản Email sinh viên Bách khoa"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-email-sinh-vien-2025")
