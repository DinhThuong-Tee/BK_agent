"""Import CTSV handbook article DocumentID 47 ("Hướng dẫn thủ tục di chuyển nghĩa vụ quân sự (NVQS)"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-di-chuyen-nvqs-2025")
