"""The one way a tool runs (docs/mcp_server_plan.md, «Executor»): MCP ``tools/call`` and the tool's HTTP route both
call ``Executor.call``, so they behave the same.

1. the caller's face of the tool (core/registry.py ``Tool.face``): a ``trusted`` call (the app's own agent loop,
   ``Config.app_key``) gets every tool; any other caller is an outside agent, for which a tool on the student's data is
   PERMISSION_DENIED at once (owner, 2026-12-25; DECISIONS.md D32) and the others take its schema and handler. Then the
   size of the arguments (``max_input_bytes``) and that input schema: a bad call never reaches the handler. Then, for an
   outside agent, the student's «Cho agent ngoài gọi» switch of the tool's sub-server (core/switches.py): off is
   PERMISSION_DENIED;
2. a slot of the tool's ``max_concurrency`` (waits at most 5 s, else TIMEOUT: the tool is busy);
3. the handler on the pool, waited for at most the tool's ``timeout_s``. A handler that runs over keeps its slot until
   it really ends, so a hung tool cannot pile up threads; its late result is dropped. An outside agent's handler runs
   with the student's stores closed (core/owner_data.py) and reaches only the app routes with no student data
   (core/upstream.py ``OUTSIDE_ROUTES``), so a handler that reads them by mistake fails instead of answering;
4. the output: a dict, matching ``outputSchema`` when the tool has one; a long one is also written to
   ``results_dir`` and linked (``resource_link``), except the data of an outside agent's user, which is not kept here;
5. errors: ``ToolError`` keeps its code; anything else is INTERNAL with the request id, the trace only in the log.

An ``async_job`` tool is checked (1) at once and answers with a job id; steps 2-5 run as the job.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from mcp_servers.core import logging as mcp_logging
from mcp_servers.core import owner_data, sandbox, switches
from mcp_servers.core.config import Config
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.jobs import Jobs
from mcp_servers.core.registry import Face, Registry, Tool
from mcp_servers.core.upstream import AppClient, OutsideClient

SLOT_WAIT_S = 5.0
PREVIEW_CHARS = 2_000
RESULT_TTL_S = 24 * 3600
log = mcp_logging.get("executor")


class UnknownTool(LookupError):
    """No tool of that name is served (a protocol error, not a tool result). ``reasons`` when it was left out."""

    def __init__(self, name: str, reasons: list[str] | None = None):
        super().__init__(name)
        self.name, self.reasons = name, reasons


@dataclass
class Context:
    """What a handler gets beside its arguments."""
    request_id: str
    tool: str
    config: Config
    registry: Registry
    dry_run: bool
    _upstream: Callable[[], AppClient]
    trusted: bool = False  # the app's own agent; False: an agent outside it

    @property
    def upstream(self) -> AppClient | OutsideClient:
        return self._upstream() if self.trusted else OutsideClient(self._upstream())

    def path(self, value: object) -> Path:
        """A path argument, checked against the allowed folders (sandbox)."""
        return sandbox.resolve(value, self.config.allowed_roots)


@dataclass
class Outcome:
    request_id: str
    tool: str
    structured: dict | None = None
    error: ToolError | None = None
    duration_ms: float = 0.0
    saved: Path | None = None  # the whole result, when it was too long for the text
    job_id: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def text(self, max_chars: int) -> str:
        if self.error:
            data = {**self.error.as_dict(), "request_id": self.request_id}
            return "\n".join(f"{key}: {value}" for key, value in data.items())
        whole = json.dumps(self.structured, ensure_ascii=False)
        if self.saved is None or len(whole) <= max_chars:
            return whole
        return (f"Kết quả dài {len(whole)} ký tự, đã ghi đủ vào {self.saved} (resource_link bên dưới). "
                f"Phần đầu: {whole[:min(PREVIEW_CHARS, max_chars)]}")

    def mcp_result(self, max_chars: int) -> dict:
        content: list[dict] = [{"type": "text", "text": self.text(max_chars)}]
        if self.error:
            return {"content": content, "isError": True}
        if self.saved is not None:
            content.append({"type": "resource_link", "uri": self.saved.as_uri(), "name": self.saved.name,
                            "mimeType": "application/json"})
        return {"content": content, "structuredContent": self.structured, "isError": False}

    def http_body(self) -> dict:
        if self.error:
            return {"ok": False, "request_id": self.request_id, "error": self.error.as_dict()}
        body = {"ok": True, "request_id": self.request_id, "result": self.structured}
        if self.saved is not None:
            body["saved"] = str(self.saved)
        return body


@dataclass
class Metrics:
    """Calls by (tool, status) and their total time, for /metrics."""
    calls: dict[tuple[str, str], int] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, tool: str, status: str, duration_ms: float) -> None:
        with self._lock:
            self.calls[(tool, status)] = self.calls.get((tool, status), 0) + 1
            self.seconds[tool] = self.seconds.get(tool, 0.0) + duration_ms / 1000

    def snapshot(self) -> tuple[dict[tuple[str, str], int], dict[str, float]]:
        with self._lock:
            return dict(self.calls), dict(self.seconds)


class Executor:
    def __init__(self, registry: Registry, config: Config, upstream: AppClient | None = None):
        self.registry, self.config = registry, config
        self.metrics = Metrics()
        self._pool = ThreadPoolExecutor(max_workers=config.workers, thread_name_prefix="mcp-tool")
        self.jobs = Jobs(self._pool)
        # The app's agent and the agents outside it have slots of their own: a window waiting three minutes for an
        # outside agent's user to sign in never keeps the student's own call waiting.
        self._slots = {(name, trusted): threading.BoundedSemaphore(tool.manifest.max_concurrency)
                       for name, tool in registry.tools.items() for trusted in (True, False)}
        self._upstream = upstream
        self._upstream_lock = threading.Lock()

    def upstream(self) -> AppClient:
        with self._upstream_lock:
            if self._upstream is None:
                self._upstream = AppClient(self.config.app_url, self.config.upstream_timeout_s, app_key=self.config.app_key)
            return self._upstream

    def upstream_state(self) -> str:
        """The app's state as the breaker sees it (closed, open, half-open), or «unused»; opens no connection."""
        return self._upstream.breaker.state if self._upstream is not None else "unused"

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        if self._upstream is not None:
            self._upstream.close()

    def call(self, name: str, arguments: object, request_id: str | None = None, trusted: bool = False) -> Outcome:
        """Run tool ``name``. Raises UnknownTool when no such tool is served; every other failure is an Outcome."""
        tool = self.registry.get(name)
        if tool is None:
            raise UnknownTool(name, self.registry.rejected.get(name))
        outcome = Outcome(request_id or uuid.uuid4().hex[:16], name)
        started = time.perf_counter()
        try:
            face = self._checked_face(tool, trusted)
            arguments = self._checked_input(tool, face, arguments)
            if not trusted:
                self._checked_switch(tool)
        except ToolError as failure:
            outcome.error = failure
            return self._done(outcome, started)
        if tool.manifest.async_job:
            job = self.jobs.submit(name, lambda: self._job(tool, face, arguments, outcome.request_id, trusted))
            outcome.structured = {"job_id": job.id, "status": job.status, "poll": f"/jobs/{job.id}"}
            outcome.job_id = job.id
            return self._done(outcome, started, status="accepted")
        return self._done(self._run(tool, face, arguments, outcome, trusted), started)

    def _job(self, tool: Tool, face: Face, arguments: dict, request_id: str, trusted: bool) -> tuple[bool, dict]:
        started = time.perf_counter()
        outcome = self._done(self._run(tool, face, arguments, Outcome(request_id, tool.name), trusted), started)
        return outcome.ok, outcome.http_body()

    def _checked_face(self, tool: Tool, trusted: bool) -> Face:
        face = tool.face(trusted)
        if face is None:
            raise ToolError(ErrorCode.PERMISSION_DENIED, f"Tool {tool.name} làm việc trên dữ liệu riêng của người dùng "
                            "BK-Agent, chỉ agent của BK-Agent gọi được.", owner_data.HINT)
        return face

    def _checked_input(self, tool: Tool, face: Face, arguments: object) -> dict:
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ToolError(ErrorCode.INVALID_INPUT, "Tham số phải là một object JSON.")
        size = len(json.dumps(arguments, ensure_ascii=False).encode("utf-8"))
        limit = tool.max_input_bytes or self.config.max_input_bytes
        if size > limit:
            raise ToolError(ErrorCode.INVALID_INPUT, f"Tham số quá lớn ({size} byte, tối đa {limit}).",
                            "Gửi ít dữ liệu hơn, hoặc đưa đường dẫn tệp thay cho nội dung.")
        errors = sorted(face.input_validator.iter_errors(arguments), key=lambda error: list(error.path))
        if errors:
            parts = [f"{'/'.join(map(str, error.path)) or '(gốc)'}: {error.message}" for error in errors[:5]]
            raise ToolError(ErrorCode.INVALID_INPUT, "Tham số sai: " + "; ".join(parts),
                            f"Sửa theo inputSchema của tool {tool.name} rồi gọi lại tối đa 1 lần.")
        return arguments

    def _checked_switch(self, tool: Tool) -> None:
        server = tool.server
        if not tool.manifest.always_callable and not switches.is_on(self.config.switches_file, server):
            raise ToolError(ErrorCode.PERMISSION_DENIED, f"Server con {server} của BK-Agent chưa bật «Cho agent ngoài "
                            f"gọi», nên tool {tool.name} không chạy.", switches.HINT.format(server=server))

    def _run(self, tool: Tool, face: Face, arguments: dict, outcome: Outcome, trusted: bool) -> Outcome:
        slot = self._slots[tool.name, trusted]
        if not slot.acquire(timeout=SLOT_WAIT_S):
            outcome.error = ToolError(ErrorCode.TIMEOUT, f"Tool {tool.name} đang chạy đủ "
                                      f"{tool.manifest.max_concurrency} lời gọi cùng lúc.", "Chờ vài giây rồi gọi lại 1 lần.")
            return outcome
        context = Context(outcome.request_id, tool.name, self.config, self.registry,
                          bool(arguments.get("dry_run")) if tool.manifest.supports_dry_run else False, self.upstream,
                          trusted)

        def invoke():
            try:
                with owner_data.for_caller(trusted):
                    return face.run(arguments, context)
            finally:
                slot.release()

        try:
            future = self._pool.submit(invoke)
        except RuntimeError:  # the pool is shut down: the server is stopping
            slot.release()
            outcome.error = ToolError(ErrorCode.INTERNAL, "Server MCP đang dừng.")
            return outcome
        try:
            value = future.result(timeout=tool.timeout_s)
            outcome.structured = self._checked_output(tool, value)
            if trusted or tool.manifest.data == "shared":  # the data of an outside agent's user is never written here
                outcome.saved = self._saved(outcome)
        except FuturesTimeout:
            outcome.error = ToolError(ErrorCode.TIMEOUT, f"Tool {tool.name} chạy quá {tool.timeout_s:g} giây.")
        except ToolError as failure:
            outcome.error = failure
        except owner_data.Closed as failure:  # a handler reached for the student's data: a bug here, never an answer
            log.error("outside call of %s tried to open %s", tool.name, failure,
                      extra={"request_id": outcome.request_id, "tool_name": tool.name})
            outcome.error = ToolError(ErrorCode.PERMISSION_DENIED, f"Tool {tool.name} dừng lại vì chạm tới dữ liệu riêng "
                                      "của người dùng BK-Agent; không có gì được đọc.", owner_data.HINT)
        except Exception:
            log.exception("tool %s failed", tool.name, extra={"request_id": outcome.request_id, "tool_name": tool.name})
            outcome.error = ToolError(ErrorCode.INTERNAL, f"Lỗi nội bộ của tool {tool.name} (request_id "
                                      f"{outcome.request_id}).")
        return outcome

    def _checked_output(self, tool: Tool, value: object) -> dict:
        if not isinstance(value, dict):
            log.error("tool %s returned %s, not a dict", tool.name, type(value).__name__)
            raise ToolError(ErrorCode.INTERNAL, f"Tool {tool.name} trả kết quả sai dạng.")
        if tool.output_validator is not None:
            error = next(iter(tool.output_validator.iter_errors(value)), None)
            if error is not None:
                log.error("tool %s output does not match outputSchema at %s: %s", tool.name,
                          "/".join(map(str, error.path)) or "(root)", error.message)
                raise ToolError(ErrorCode.INTERNAL, f"Kết quả của tool {tool.name} không khớp outputSchema.")
        return value

    def _saved(self, outcome: Outcome) -> Path | None:
        """The whole result in a file when its text is longer than max_output_chars (files older than a day go)."""
        text = json.dumps(outcome.structured, ensure_ascii=False)
        if len(text) <= self.config.max_output_chars:
            return None
        folder = self.config.results_dir
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for old in folder.glob("*.json"):
            try:
                if now - old.stat().st_mtime > RESULT_TTL_S:
                    old.unlink()
            except OSError:
                pass
        path = folder / f"{outcome.tool}-{outcome.request_id}.json"
        path.write_text(text, encoding="utf-8")
        return path

    def _done(self, outcome: Outcome, started: float, status: str | None = None) -> Outcome:
        outcome.duration_ms = (time.perf_counter() - started) * 1000
        status = status or ("ok" if outcome.ok else "error")
        self.metrics.add(outcome.tool, status, outcome.duration_ms)
        mcp_logging.call_done(log, request_id=outcome.request_id, tool_name=outcome.tool,
                              duration_ms=outcome.duration_ms, status=status,
                              error_code=outcome.error.code.value if outcome.error else None)
        return outcome
