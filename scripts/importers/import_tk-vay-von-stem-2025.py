"""Import tk-vay-von-stem-2025; spec in _outside_ref.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._outside_ref import main

if __name__ == "__main__":
    main("tk-vay-von-stem-2025")
