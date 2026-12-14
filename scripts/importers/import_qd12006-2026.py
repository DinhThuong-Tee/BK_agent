from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._runner import run

if __name__ == "__main__":
    run("qd12006-2026", "scripts.qd12006_tables", "zz_z_hoc_phi_2026_qd12006*.md")
