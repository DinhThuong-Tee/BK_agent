from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._runner import run

if __name__ == "__main__":
    run("qd10728-2025", "scripts.import_ngoai_ngu_k70", "zz_ngoai_ngu_k70_qd10728.md")
