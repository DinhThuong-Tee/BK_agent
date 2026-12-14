"""Compatibility entry point for the structured QD 12006 importer."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.qd12006_tables import main


if __name__ == "__main__":
    main()
