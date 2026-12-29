"""The settings' paths, the one settings object, and the .env read once from the repo."""

import importlib
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_old_and_new_settings_share_root_and_objects():
    old = importlib.import_module("app.core.settings")
    new = importlib.import_module("app.core.settings")
    assert not hasattr(new, "ROOT")  # the roots are app.core.paths's, under their own names
    assert old.settings is new.settings
    assert old.AppSettings is new.AppSettings
    assert old.settings.root == ROOT
    assert old.settings.input_dir == ROOT / "input"
    assert old.settings.output_dir == ROOT / "output"


def test_dotenv_is_loaded_once_from_repository_root():
    # A fresh interpreter proves the import-time call count without reloading
    # the live settings class that other tests may have patched.
    script = """
import importlib
from pathlib import Path
from unittest.mock import patch
with patch('dotenv.load_dotenv') as load:
    old = importlib.import_module('app.core.settings')
    new = importlib.import_module('app.core.settings')
    assert new.settings.root == Path.cwd()
    assert old.settings is new.settings
    assert load.call_count == 1
    assert Path(load.call_args.args[0]) == Path.cwd() / '.env'
"""
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
