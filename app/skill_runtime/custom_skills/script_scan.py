"""Which scripts of a shared skill (no skill.yaml) can run in the sandbox, and how they are called, read from the source
alone: nothing runs here (skill_import.py uses it at upload; owner, 2026-12-28).

A shared SKILL.md only says ``python scripts/x.py data.csv --format json``. From the code this module finds the scripts
meant to be run (``if __name__ == "__main__"``, or named in SKILL.md), the modules of the package each one needs, what the sandbox lacks
(another library, the network, other programs) and the command-line options for the model. It is a guide for the
student's review and the model's call, not a barrier: a script can hide its imports. The sandbox (sandbox.py) is the barrier.
"""
from __future__ import annotations

import ast
import re
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.skill_runtime.custom_skills import libraries, sandbox

USAGE_CHARS = 1200
DESCRIPTION_CHARS = 300
# Standard modules the pinned Python WebAssembly does not have (each one imported in it, 2026-12-28; the package test
# test_the_missing_modules_are_those_of_the_runtime checks the list against the runtime).
MISSING = {"bz2", "ctypes", "curses", "ensurepip", "fcntl", "grp", "gzip", "lzma", "mmap", "msvcrt", "multiprocessing", "nt", "pty",
           "pwd", "readline", "resource", "sqlite3", "ssl", "syslog", "termios", "tkinter", "tty", "turtle", "venv", "winreg",
           "winsound", "zlib"}
WITH_ZLIB = {"gzip", "zlib"}  # there with the Python of scripts/build_sandbox_python.py
NETWORK = {"socket", "socketserver", "smtplib", "ftplib", "imaplib", "poplib", "ssl", "xmlrpc", "http.client", "http.server",
           "urllib.request", "webbrowser"}
PROGRAMS = {"subprocess", "multiprocessing", "pty"}
_IMPORT_ERRORS = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


@dataclass(frozen=True)
class Script:
    path: str
    problem: str | None = None  # why it cannot run in the sandbox; None when it can
    needs: frozenset[str] = field(default_factory=frozenset)  # the package's own .py files it imports
    description: str = ""
    usage: str = ""


def _leaves(statements: list[ast.stmt]) -> bool:
    """An ``except ImportError`` that ends the script ("pip install x") makes the import a required one."""
    for node in (inner for statement in statements for inner in ast.walk(statement)):
        if isinstance(node, ast.Raise) or isinstance(node, ast.Call) and (
                getattr(node.func, "id", None) in {"exit", "quit"} or getattr(node.func, "attr", None) in {"exit", "_exit"}):
            return True
    return False


def _imports(statements: list[ast.stmt]) -> set[str]:
    """The modules imported when the file loads: not those of functions, of ``if TYPE_CHECKING`` or with a fallback."""
    found: set[str] = set()
    for node in statements:
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level or not base:
                found |= {f".{base or alias.name}" for alias in node.names}
            elif base in {"urllib", "http", "xml", "concurrent", "importlib"}:
                found |= {f"{base}.{alias.name}" for alias in node.names}
            else:
                found.add(base)
        elif isinstance(node, ast.If):
            if "TYPE_CHECKING" not in ast.dump(node.test):
                found |= _imports(node.body)
            found |= _imports(node.orelse)
        elif isinstance(node, ast.With):
            found |= _imports(node.body)
        elif isinstance(node, ast.Try):
            caught = [handler for handler in node.handlers if handler.type is None or any(
                getattr(name, "id", None) in _IMPORT_ERRORS for name in ast.walk(handler.type))]
            if not caught or any(_leaves(handler.body) for handler in caught):
                found |= _imports(node.body)
            found |= _imports(node.finalbody)
    return found


def _is_main(tree: ast.Module) -> bool:
    return any(isinstance(node, ast.If) and "__name__" in ast.dump(node.test) and "__main__" in ast.dump(node.test)
               for node in tree.body)


def _local(module: str, path: str, sources: dict[str, str]) -> list[str]:
    """The package's own files that ``module`` may be: next to the importing file first, else anywhere in the package
    (scripts often add a folder to sys.path)."""
    parts = module.lstrip(".").split(".")
    folder = PurePosixPath(path).parent
    for depth in range(len(parts), 0, -1):
        tail = "/".join(parts[:depth])
        near = [f"{folder}/{tail}.py", f"{folder}/{tail}/__init__.py"]
        hits = [name for name in near if name in sources] or [
            name for name in sources if name.endswith((f"/{tail}.py", f"/{tail}/__init__.py"))]
        if hits:
            # A package is imported with its __init__ files; its other modules are found when they are imported.
            return hits[:1]
    return []


def _problem(modules: set[str]) -> str | None:
    roots = {module: module.split(".")[0] for module in modules if not module.startswith(".")}
    others = sorted({root for root in roots.values() if root not in sys.stdlib_module_names | libraries.modules()})
    if others:
        return "cần thư viện ngoài: " + ", ".join(others[:4])
    if any(module in PROGRAMS or root in PROGRAMS for module, root in roots.items()):
        return "cần chạy chương trình khác"
    if any(module in NETWORK or root in NETWORK for module, root in roots.items()):
        return "cần mạng"
    missing = sorted({root for root in roots.values() if root in MISSING and not (root in WITH_ZLIB and sandbox.has_zlib())})
    return "cần module sandbox không có: " + ", ".join(missing[:4]) if missing else None


def _constant(node: ast.AST | None):
    return node.value if isinstance(node, ast.Constant) else None


def _line(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _options(tree: ast.Module) -> list[str]:
    """One line for each argparse option and sub-command, in source order."""
    calls = sorted((node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"add_argument", "add_parser"}), key=lambda node: (node.lineno, node.col_offset))
    lines = []
    for call in calls:
        names = [value for value in map(_constant, call.args) if isinstance(value, str)]
        if not names:
            continue
        options = {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg}
        text = _constant(options.get("help"))
        text = f": {_line(text, 120)}" if isinstance(text, str) and text.strip() else ""
        if call.func.attr == "add_parser":
            lines.append(f"lệnh con {names[0]}{text}")
            continue
        flag = names[0].startswith("-")
        choices = options.get("choices")
        values = [str(value) for value in map(_constant, choices.elts) if value is not None] \
            if isinstance(choices, (ast.List, ast.Tuple, ast.Set)) else []
        value = "{" + ",".join(values[:12]) + "}" if values else "GIÁ_TRỊ"
        switch = str(_constant(options.get("action")) or "") in {"store_true", "store_false", "count", "version", "help"}
        nargs = _constant(options.get("nargs"))
        notes = [note for note, on in (("bắt buộc", _constant(options.get("required")) is True or not flag and nargs not in {"?", "*"}),
                                       ("nhiều giá trị", nargs in {"*", "+"} or isinstance(nargs, int) and nargs > 1)) if on]
        shown = "/".join(names) if flag else names[0] + (f" {value}" if values else "")
        lines.append(shown + (f" {value}" if flag and not switch else "") + (f" ({', '.join(notes)})" if notes else "") + text)
    return lines


def _usage(tree: ast.Module, source: str) -> str:
    lines = _options(tree)
    if not lines:
        about = re.sub(r"\n{2,}", "\n", (ast.get_docstring(tree) or "").strip())
        lines = [line.strip() for line in about.splitlines()[1:] if line.strip()][:12]
        if not lines:
            return "đọc sys.argv; cách gọi ở HƯỚNG DẪN" if "sys.argv" in source else "không có tham số"
    kept, room = [], USAGE_CHARS
    for line in lines:
        if len(line) + 2 > room:
            kept.append("…")
            break
        kept.append(line)
        room -= len(line) + 2
    return "\n".join(kept)


def _description(tree: ast.Module, path: str) -> str:
    about = (ast.get_docstring(tree) or "").strip()
    if not about:
        about = next((value for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "ArgumentParser"
                      for value in [_constant(next((k.value for k in node.keywords if k.arg == "description"), None))]
                      if isinstance(value, str) and value.strip()), "")
    first = next((line for line in about.splitlines() if line.strip(" =-#*")), "")
    return _line(first, DESCRIPTION_CHARS) or PurePosixPath(path).stem


def scan(sources: dict[str, str], instructions: str = "") -> list[Script]:
    """The scripts of ``sources`` ({"scripts/x.py": source}) that are meant to be run, each with its problem or None."""
    trees: dict[str, ast.Module | None] = {}
    for name, source in sources.items():
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # an invalid escape in their code is not this app's warning
                trees[name] = ast.parse(source)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            trees[name] = None
    found = []
    for name, tree in trees.items():
        if tree is None:
            found.append(Script(name, "không đọc được mã Python"))
            continue
        if not (_is_main(tree) or name in instructions) or re.match(r"(test_|conftest)|.*_test$", PurePosixPath(name).stem):
            continue
        modules, needs, queue, broken = set(), set(), [name], False
        while queue:
            current = queue.pop()
            if trees[current] is None:
                broken = True
                continue
            for module in _imports(trees[current].body):
                own = _local(module, current, sources)
                for path in own:
                    if path != name and path not in needs:
                        needs.add(path)
                        queue.append(path)
                if not own:
                    modules.add(module)
        # A folder's __init__.py runs before its modules.
        needs |= {f"{parent}/__init__.py" for path in list(needs) for parent in PurePosixPath(path).parents
                  if f"{parent}/__init__.py" in sources}
        problem = "không đọc được mã Python" if broken else _problem(modules)
        found.append(Script(name, problem, frozenset(needs), _description(tree, name), _usage(tree, sources[name])))
    return found
