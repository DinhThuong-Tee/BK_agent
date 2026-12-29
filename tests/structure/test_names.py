"""A function that uses a name its module does not have fails only when it runs: the desktop shell lost ``bring_forward`` that
way when a function was cut in two (2026-12-30), and no test opens a real window. This reads the code without running it."""
import builtins
import dis
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("app", "desktop", "mcp_servers", "skills", "scripts")
GIVEN = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__package__", "__spec__", "__path__", "__annotations__",
                              "__conditional_annotations__"}


def missing(source: str, name: str = "<code>") -> set[tuple[str, int]]:
    """(name, line) of each name that is read from the module but that the module never gets."""
    has, read, codes = set(GIVEN), set(), [compile(source, name, "exec")]
    module = codes[0]
    while codes:
        code = codes.pop()
        codes += [part for part in code.co_consts if isinstance(part, types.CodeType)]
        line = code.co_firstlineno
        for step in dis.get_instructions(code):
            line = getattr(step.positions, "lineno", None) or line
            if step.opname == "STORE_GLOBAL" or (code is module and step.opname == "STORE_NAME"):
                has.add(step.argval)
            elif step.opname == "LOAD_GLOBAL" or (code is module and step.opname == "LOAD_NAME"):
                read.add((step.argval, line))
            elif step.opname == "CALL_INTRINSIC_1" and step.argrepr == "INTRINSIC_IMPORT_STAR":
                return set()
    return {(name, line) for name, line in read if name not in has}


def test_it_sees_a_name_that_is_not_there():
    assert missing("def f():\n    from a import b\n    b()\ndef g():\n    return lambda: b()\n") == {("b", 5)}
    assert not missing("import os\ndef f(x):\n    global y\n    y = [os for _ in range(x)]\ndef g(): return y, __file__\n")


@pytest.mark.parametrize("folder", FOLDERS)
def test_every_name_a_module_uses_is_there(folder):
    wrong = []
    for path in sorted([*(ROOT / folder).rglob("*.py"), *(ROOT.glob("*.py") if folder == "desktop" else ())]):
        if not {"node_modules", "archive"} & set(path.parts):
            wrong += [f"{path.relative_to(ROOT).as_posix()}:{line} {name}" for name, line in missing(path.read_text(encoding="utf-8-sig"), str(path))]
    assert not wrong, "\n".join(wrong)
