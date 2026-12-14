from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._runner import run

if __name__ == "__main__":
    run("qd7737-2024", "scripts.import_kscs_7737", "zz_zz_kscs_qd7737.md")
