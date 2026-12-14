from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._runner import run

if __name__ == "__main__":
    run("qd5445-2025", "scripts.import_qd5445", "qd5445_*.md")
