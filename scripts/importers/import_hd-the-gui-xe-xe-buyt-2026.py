"""Import CTSV handbook article DocumentID 74 ("Hướng dẫn làm Thẻ gửi xe trong trường và làm vé xe buýt tháng"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-the-gui-xe-xe-buyt-2026")
