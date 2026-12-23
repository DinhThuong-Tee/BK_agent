"""The Microsoft GraphRAG CLI as a child process: one local or global query, a slot limit, a trimmed environment and a fallback
model when the configured one fails fast. Split out of retrieval.py (BM25/LinearRAG) on 2026-12-08."""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from app.core import progress

logger = logging.getLogger(__name__)


GRAPH_RESPONSE_TYPE = "Ngắn gọn, có các ý chính và chỉ dùng dữ liệu được truy xuất."
GRAPH_TIMEOUT_SECONDS = 45
# Each GraphRAG query is a child process with its own model calls: at most this many run at once, and a
# question that cannot get a slot quickly is answered from the passages alone (review F087).
GRAPH_MAX_CONCURRENT = 2
GRAPH_QUEUE_SECONDS = 5
_GRAPH_SLOTS = threading.BoundedSemaphore(GRAPH_MAX_CONCURRENT)
# Global search reads every community report up to its level (measured at level 2: 161 model calls, ~1.85 M input
# tokens, ~50 s; docs/search_modes_plan.md mục 4), so it gets a longer limit and a slot of its own. Under the 110 s
# the MCP tool waits for POST /retrieval.
GLOBAL_TIMEOUT_SECONDS = 100
_GLOBAL_SLOTS = threading.BoundedSemaphore(1)
CANCEL_POLL_SECONDS = 0.5
# GraphRAG's own text when no community report was relevant (graphrag global_search_reduce_system_prompt).
_NO_DATA = "I am sorry but I am unable to answer"
# The child gets the OS basics and the variables settings.yaml names, not every secret of the app (review F140).
_CHILD_ENV_NAMES = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
                    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "LANG", "LC_ALL", "VIRTUAL_ENV",
                    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
                    "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "TIKTOKEN_CACHE_DIR")
_CHILD_ENV_PREFIXES = ("GRAPHRAG_",)


def graph_child_env(root: Path) -> dict[str, str]:
    try:
        named = re.findall(r"\$\{(\w+)\}", (Path(root) / "settings.yaml").read_text(encoding="utf-8"))
    except OSError:
        named = []
    wanted = {name.upper() for name in (*_CHILD_ENV_NAMES, *named)}
    env = {key: value for key, value in os.environ.items()
           if key.upper() in wanted or key.upper().startswith(_CHILD_ENV_PREFIXES)}
    env["PYTHONUTF8"] = "1"  # Windows pipes default to cp1252; the CLI crashed printing Vietnamese answers.
    return env


def graph_fallback_models() -> list[str]:
    models = (m.strip() for m in os.getenv("GRAPHRAG_QUERY_FALLBACK_MODELS", "sypham98/deepseek-flash").split(","))
    return [m for m in dict.fromkeys(models) if m][:2]


def fallback_root(root: Path, temp: Path, model: str) -> Path:
    """A scratch GraphRAG root: settings.yaml with another default_completion_model and absolute paths to the
    project's vectors, prompts and cache (as scripts/eval_graph_questions.py stages a comparison run)."""
    text = (Path(root) / "settings.yaml").read_text(encoding="utf-8")
    text, count = re.subn(r"(?m)^(  default_completion_model:\n(?:    .*\n)*?    model:)[^\n#]*",
                          lambda m: f"{m[1]} {model} ", text)
    if count != 1:
        raise ValueError("default_completion_model.model not found in settings.yaml")
    base = Path(root).resolve().as_posix()
    text = re.sub(r"(?m)^(\s*db_uri:)\s*(\S+)", lambda m: f"{m[1]} {base}/{m[2].strip(chr(34))}", text)
    text = re.sub(r'(?m)^(\s*base_dir:\s*)"(cache|logs)"', lambda m: f'{m[1]}"{base}/{m[2]}"', text)
    text = text.replace('"prompts/', f'"{base}/prompts/')
    (temp / "settings.yaml").write_text(text, encoding="utf-8")
    return temp


def _run_cancellable(command: list[str], timeout: float, options: dict) -> subprocess.CompletedProcess:
    """``subprocess.run`` that also ends the child when the student presses Dừng: a global query left running would
    go on paying for its model calls."""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options) as child:
        deadline = time.monotonic() + timeout
        try:
            while True:
                progress.checkpoint()
                try:
                    out, err = child.communicate(timeout=CANCEL_POLL_SECONDS)
                    return subprocess.CompletedProcess(command, child.returncode, out, err)
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise
        finally:
            if child.poll() is None:
                child.kill()


class MicrosoftGraphRAGAdapter:
    """Calls the Microsoft GraphRAG CLI in a child process once its output index exists.

    Kept out of process on purpose: running graphrag.api in the app (tried 16/11/2026) loaded litellm,
    whose async HTTP clients import modules from __del__ at interpreter exit; the old worker then
    deadlocked on uvicorn --reload and the server stopped answering. A child process also gives a hard
    timeout that kills a stuck query, which asyncio.wait_for cannot do for blocking calls.
    """

    def __init__(self, root: Path, output_dir: Path, enabled: bool, *, global_enabled: bool = True,
                 global_level: int = 0) -> None:
        self.root, self.output_dir, self.enabled = root, output_dir, enabled
        self.global_enabled, self.global_level = global_enabled, global_level

    def warm(self) -> bool:
        """Nothing to preload: each query runs in its own process."""
        return False

    @staticmethod
    def _executable() -> str | None:
        """The CLI next to this Python first (the venv's own), then one on PATH.

        The desktop app starts ``.venv\\Scripts\\pythonw.exe`` without activating the venv, so PATH alone found
        another Python's ``graphrag.exe`` (a different install and version)."""
        sibling = Path(sys.executable).with_name("graphrag.exe")
        if sibling.exists():
            return str(sibling)
        return shutil.which("graphrag")

    @property
    def ready(self) -> bool:
        return self.enabled and self.output_dir.exists() and any(self.output_dir.iterdir()) and self._executable() is not None

    def query(self, question: str, method: str = "local") -> tuple[str | None, str | None]:
        """(GraphRAG's text, None) or (None, why not). ``method`` is "local" or "global"."""
        if not self.enabled:
            return None, self.DISABLED
        if not self.output_dir.exists() or not any(self.output_dir.iterdir()):
            return None, self.NO_INDEX
        # A failed global query is not retried with a fallback model: it would pay for every map call twice.
        answer, status = (self._query_cli(question, method="global") if method == "global"
                          else self._query_with_fallback(question))
        if answer is not None and (not answer or answer.startswith(_NO_DATA)):
            return None, self.QUERY_FAILED
        return answer, status

    # Shown to the student (RetrievalStatus.graph_message); the CLI's own error stays in the log, since its last
    # line can name local paths or configuration (plan item Q3).
    QUERY_FAILED = "GraphRAG chưa trả lời được câu này; câu trả lời dựa trên các văn bản tìm được."
    DISABLED = "GraphRAG đang tắt; câu trả lời dựa trên các văn bản tìm được."
    NO_INDEX = "GraphRAG chưa có dữ liệu chỉ mục; câu trả lời dựa trên các văn bản tìm được."
    NOT_INSTALLED = "GraphRAG chưa được cài trên máy chủ; câu trả lời dựa trên các văn bản tìm được."
    TIMED_OUT = "GraphRAG không trả lời kịp; câu trả lời dựa trên các văn bản tìm được."
    BUSY = "GraphRAG đang bận với các câu hỏi khác; câu trả lời dựa trên các văn bản tìm được."

    def _query_cli(self, question: str, root: Path | None = None,
                   method: str = "local") -> tuple[str | None, str | None]:
        root = root or self.root
        executable = self._executable()
        if not executable:
            return None, self.NOT_INSTALLED
        whole = method == "global"
        slots, timeout = (_GLOBAL_SLOTS, GLOBAL_TIMEOUT_SECONDS) if whole else (_GRAPH_SLOTS, GRAPH_TIMEOUT_SECONDS)
        if not slots.acquire(timeout=GRAPH_QUEUE_SECONDS):
            logger.warning("graphrag_query_busy method=%s", method)
            return None, self.BUSY
        try:
            command = [
                executable, "query",
                "--root", str(root),
                "--data", str(self.output_dir),
                "--method", method,
                "--response-type", GRAPH_RESPONSE_TYPE,
                *(["--community-level", str(self.global_level), "--no-dynamic-selection"] if whole else []),
                "--", question,  # a question starting with "-" is still the question, not an option (Q4)
            ]
            options = dict(
                cwd=self.root, text=True, encoding="utf-8", errors="replace", env=graph_child_env(self.root),
                # the desktop app runs under pythonw (no console): without this every query opened a terminal window
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            completed = (_run_cancellable(command, timeout, options) if whole
                         else subprocess.run(command, capture_output=True, timeout=timeout, check=False, **options))
        except subprocess.TimeoutExpired:
            logger.warning("graphrag_query_timeout method=%s seconds=%s", method, timeout)
            return None, self.TIMED_OUT
        except OSError as exc:  # the CLI could not start; the BM25 answer must still be given (review F046)
            logger.warning("graphrag_query_start_failed error=%s", type(exc).__name__)
            return None, self.QUERY_FAILED
        finally:
            slots.release()
        if completed.returncode:
            detail = (completed.stderr or completed.stdout).strip().splitlines()
            logger.warning("graphrag_query_failed returncode=%s detail=%s", completed.returncode,
                           detail[-1][:300] if detail else "")
            return None, self.QUERY_FAILED
        return completed.stdout.strip(), None

    def _query_with_fallback(self, question: str) -> tuple[str | None, str | None]:
        """The configured query model, then GRAPHRAG_QUERY_FALLBACK_MODELS when it fails fast (an error, not a
        timeout): one reseller lost rouyea98/deepseek-flash for a while on 25/11/2026 (503, then 404)."""
        started = time.monotonic()
        answer, status = self._query_cli(question)
        if status != self.QUERY_FAILED:
            return answer, status
        for model in graph_fallback_models():
            if time.monotonic() - started > GRAPH_TIMEOUT_SECONDS / 2:
                break  # no time left for a second full query
            with tempfile.TemporaryDirectory(prefix="graph-fallback-") as temp:
                try:
                    staged = fallback_root(self.root, Path(temp), model)
                except (OSError, ValueError) as exc:
                    logger.warning("graphrag_query_fallback_unavailable error=%s", type(exc).__name__)
                    break
                answer, status = self._query_cli(question, root=staged)
            logger.warning("graphrag_query_fallback model=%s ok=%s", model, status is None)
            if status != self.QUERY_FAILED:
                return answer, status
        return answer, status
