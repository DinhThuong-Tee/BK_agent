"""What belongs to the user is never reached from the program's folder (bước 8a of docs/packaging_plan.md): a path into
``data/``, ``logs/``, ``user_skills/``, ``user_mcp/`` or ``.cache/`` starts from ``HOME``, or from ``CORPUS`` for the
regulations. An update replaces the program's folder whole, so a file written there would be lost."""
import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
USER_FOLDERS = {"data", "logs", "user_skills", "user_mcp", ".cache", "memories"}
ROOTS = {"HOME", "CORPUS"}
CORPUS_FILES = {("data", "corpus_sources"), ("data", "corpus_updates"), ("data", "source_registry.json"),
                (".cache", "embeddings", "regulations.npz")}
# Where the roots are found.
FOUND_IN = {"app/core/paths.py", "mcp_servers/core/config.py"}


def code_files() -> list[Path]:
    """What runs in the app and the MCP server; not the tests nor the developer's scripts."""
    files = [REPO / "run_local.py", REPO / "bk_agent.py"]
    for package in ("app", "desktop", "mcp_servers", "skills"):
        files += [path for path in (REPO / package).rglob("*.py")
                  if not {"tests", "scripts"} & set(path.relative_to(REPO).parts) and path.name != "conftest.py"]
    return files


def joined(node: ast.AST) -> tuple[ast.AST, list[str]]:
    """(HOME, ["data", "x"]) of ``HOME / "data" / "x"`` or ``HOME.joinpath("data", "x")``."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        base, parts = joined(node.left)
        return base, [*parts, node.right.value if isinstance(node.right, ast.Constant) else "?"]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("joinpath", "join"):
        base, parts = joined(node.func.value)
        arguments = node.args
        if node.func.attr == "join" and arguments:  # os.path.join(root, "data")
            (base, parts), arguments = joined(arguments[0]), arguments[1:]
        return base, [*parts, *(part.value if isinstance(part, ast.Constant) else "?" for part in arguments)]
    return node, []


def first_folder(parts: list) -> str:
    return next(iter(str(part).replace("\\", "/").split("/")[0] for part in parts), "")


def wrong_paths(source: str) -> list[str]:
    found, nodes = [], list(ast.walk(ast.parse(source)))
    # Only whole paths: ``HOME / "data"`` inside ``HOME / "data" / "x"`` is not one.
    inner = {id(node.left) for node in nodes if isinstance(node, ast.BinOp)}
    inner |= {id(node.value) for node in nodes if isinstance(node, ast.Attribute)}
    for node in nodes:
        base, parts = joined(node)
        if id(node) in inner or first_folder(parts) not in USER_FOLDERS:
            continue
        name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
        corpus = any(tuple(parts[:len(known)]) == known for known in CORPUS_FILES)
        if name not in ROOTS or (name == "CORPUS") != corpus:
            found.append(f"dòng {node.lineno}: {ast.unparse(node)}")
    return found


def test_the_users_folders_are_reached_only_from_home():
    wrong = {path.relative_to(REPO).as_posix(): found for path in code_files()
             if path.relative_to(REPO).as_posix() not in FOUND_IN and (found := wrong_paths(path.read_text(encoding="utf-8")))}
    assert wrong == {}


def test_the_check_sees_the_ways_a_path_is_written():
    for line in ('ROOT / "data" / "x.json"', 'PROGRAM / "logs"', 'Path(__file__).resolve().parents[2] / "user_skills"',
                 'PROGRAM / "data/x.json"', 'PROGRAM.joinpath(".cache", "x")', 'os.path.join(PROGRAM, "data")',
                 'CORPUS / "data" / "chat.sqlite3"', 'HOME / "data" / "source_registry.json"', 'CORPUS / "data"'):
        assert wrong_paths(line), line
    for line in ('HOME / "data" / "chat.sqlite3"', 'paths.HOME / "logs"', 'CORPUS / "data" / "corpus_sources"',
                 'PROGRAM / "config" / "persona.yaml"', '", ".join(names)', 'CORPUS / "input"', 'folder / "x"'):
        assert not wrong_paths(line), line


def test_no_module_works_out_the_repos_folder_by_itself():
    """``Path(__file__).resolve().parents[n]`` is the program's folder: one place knows it, so one place can change it."""
    alone = [path.relative_to(REPO).as_posix() for path in code_files()
             if "Path(__file__).resolve().parents[" in path.read_text(encoding="utf-8")]
    assert sorted(alone) == sorted(FOUND_IN)
