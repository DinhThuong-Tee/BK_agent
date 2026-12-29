"""A packaged app of version 1.0.0 on empty folders of the test: the program, the student's data, and no feed yet."""
import json

import pytest

from app.core import backup, paths
from app.core.updates import opening, regulations, service, setup_program


@pytest.fixture
def home(tmp_path, monkeypatch):
    program, folder = tmp_path / "program", tmp_path / "home"
    (folder / "data").mkdir(parents=True)
    program.mkdir()
    (program / paths.RELEASE).write_text(json.dumps({"app": "1.0.0", "corpus": "2026.12.29"}), encoding="utf-8")
    for module, name, value in (
            (paths, "PACKAGED", True), (paths, "PROGRAM", program), (paths, "HOME", folder), (paths, "APP_VERSION", "1.0.0"),
            (paths, "CORPUS_VERSION", "2026.12.29"), (opening, "FILE", folder / "data" / "opening.json"), (opening, "_trying", False),
            (setup_program, "FOLDER", folder / "updates"), (setup_program, "LOG", folder / "logs" / "setup.log"),
            (regulations, "FOLDER", folder / "corpus"), (service, "FILE", folder / "data" / "updates.json"), (service, "_started", -1000.0),
            (service, "_now", {"phase": "idle", "message": "", "trouble": "", "failed_at": None, "thread": None}),
            (backup, "FOLDER", folder / "backups"), (backup, "ASKED", folder / "asked.json"),
            (backup, "UPLOADED", folder / "backups" / "tu-tep.zip")):
        monkeypatch.setattr(module, name, value)
    return folder
