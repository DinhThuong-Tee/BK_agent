"""Import CTSV handbook article DocumentID 132 ("Hướng dẫn kiểm tra dung lượng và sao lưu dữ liệu trên OneDrive về máy tính"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-onedrive-2026")
