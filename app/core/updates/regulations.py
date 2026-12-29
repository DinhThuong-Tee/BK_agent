"""Newer regulations: the package of scripts/release/corpus.py in a ZIP, put in ``HOME/corpus/<version>``, where
app/core/paths.py picks the newest when the app opens again. The ones in use now stay beside them until then."""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from app.core import paths
from app.core.files import put_in_place

FOLDER = paths.HOME / "corpus"
HOLDS = ("input", "data", "config")  # what every package has at its top


def newest() -> str | None:
    """The version the app will use the next time it opens."""
    here = [paths.CORPUS_VERSION] + ([folder.name for folder in FOLDER.iterdir()] if FOLDER.is_dir() else [])
    return max(here, key=paths.version_key)


def unpack(archive: Path, version: str) -> None:
    """``archive`` has been checked against the owner's signature. Its folder gets its name only when all of it is there."""
    partial = FOLDER / f".{version}"  # no version by that name: paths.py passes over it
    shutil.rmtree(partial, ignore_errors=True)
    with zipfile.ZipFile(archive) as package:
        package.extractall(partial)
    if not all((partial / name).is_dir() for name in HOLDS):
        shutil.rmtree(partial, ignore_errors=True)
        raise ValueError("not a package of regulations")
    put_in_place(partial, FOLDER / version)


def clean() -> None:
    """Keep the ones in use and what is newer; drop older ones and what a cut-off unpacking left."""
    if FOLDER.is_dir():
        for folder in FOLDER.iterdir():
            if paths.version_key(folder.name) < paths.version_key(paths.CORPUS_VERSION):
                shutil.rmtree(folder, ignore_errors=True)
