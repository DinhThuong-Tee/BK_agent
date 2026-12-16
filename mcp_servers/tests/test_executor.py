"""The executor: input checked first, timeout, concurrency, errors mapped without traces, output checked, long
results saved to a file, async jobs."""
from __future__ import annotations

import threading
import time

import pytest

from mcp_servers.core.errors import ErrorCode
from mcp_servers.core.executor import Executor, UnknownTool
from mcp_servers.core.registry import load

SLOW = """
import time
def run(arguments, context):
    time.sleep(arguments.get("seconds", 0))
    return {"echo": "slow"}
"""
SLOW_SCHEMA = {"type": "object", "properties": {"seconds": {"type": "number"}}, "additionalProperties": False}


@pytest.fixture
def make(config):
    made = []

    def build() -> Executor:
        executor = Executor(load(config, env={}), config)
        made.append(executor)
        return executor
    yield build
    for executor in made:
        executor.close()


def test_a_call_runs_the_handler(make, add_tool) -> None:
    add_tool("echo")
    outcome = make().call("echo", {"text": "xin chào"})
    assert outcome.ok and outcome.structured == {"echo": "xin chào", "dry_run": False}
    result = outcome.mcp_result(500)
    assert result["isError"] is False and result["structuredContent"]["echo"] == "xin chào"
    assert '"echo": "xin chào"' in result["content"][0]["text"]


def test_bad_input_never_reaches_the_handler(make, add_tool, tmp_path) -> None:
    marker = tmp_path / "ran"
    add_tool("echo", code=f"def run(a, c):\n    open({str(marker)!r}, 'w').close()\n    return {{'echo': ''}}\n")
    executor = make()
    for arguments in ({"text": 5}, {"other": 1}, [1], {"text": "x" * 51}):
        outcome = executor.call("echo", arguments)
        assert outcome.error.code is ErrorCode.INVALID_INPUT, arguments
    assert not marker.exists()


def test_input_size_limit(make, add_tool, config) -> None:
    add_tool("echo", inputSchema={"type": "object", "additionalProperties": False,
                                  "properties": {"text": {"type": "string"}}})
    outcome = make().call("echo", {"text": "x" * (config.max_input_bytes + 1)})
    assert outcome.error.code is ErrorCode.INVALID_INPUT and "quá lớn" in outcome.error.message


def test_a_tool_may_take_more_up_to_the_ceiling(make, add_tool, config) -> None:
    """S10: a tool.yaml may ask for a larger ``max_input_bytes`` (ocr_image's image); never past the ceiling."""
    add_tool("echo", inputSchema={"type": "object", "additionalProperties": False, "properties": {"text": {"type": "string"}}}, max_input_bytes=config.max_input_bytes * 2)
    add_tool("huge", inputSchema={"type": "object", "additionalProperties": False, "properties": {"text": {"type": "string"}}}, max_input_bytes=config.max_tool_input_bytes * 10)
    executor = make()
    assert executor.call("echo", {"text": "x" * int(config.max_input_bytes * 1.5)}).ok
    outcome = executor.call("echo", {"text": "x" * (config.max_input_bytes * 2)})
    assert outcome.error.code is ErrorCode.INVALID_INPUT and str(config.max_input_bytes * 2) in outcome.error.message
    assert executor.registry.get("huge").max_input_bytes == config.max_tool_input_bytes


def test_unknown_and_rejected_tools_raise(make, add_tool) -> None:
    add_tool("bad", name="other")
    executor = make()
    with pytest.raises(UnknownTool) as raised:
        executor.call("bad", {})
    assert raised.value.reasons
    with pytest.raises(UnknownTool):
        executor.call("missing", {})


def test_timeout(make, add_tool) -> None:
    add_tool("slow", code=SLOW, inputSchema=SLOW_SCHEMA, timeout_s=0.2, outputSchema=None)
    started = time.perf_counter()
    outcome = make().call("slow", {"seconds": 1.5})
    assert outcome.error.code is ErrorCode.TIMEOUT
    assert time.perf_counter() - started < 1.2


def test_concurrency_limit(make, add_tool, monkeypatch) -> None:
    from mcp_servers.core import executor as executor_module
    monkeypatch.setattr(executor_module, "SLOT_WAIT_S", 0.1)
    add_tool("slow", code=SLOW, inputSchema=SLOW_SCHEMA, max_concurrency=1, outputSchema=None)
    executor = make()
    first = threading.Thread(target=executor.call, args=("slow", {"seconds": 0.6}))
    first.start()
    time.sleep(0.15)
    busy = executor.call("slow", {"seconds": 0})
    first.join()
    assert busy.error.code is ErrorCode.TIMEOUT and "cùng lúc" in busy.error.message
    assert executor.call("slow", {"seconds": 0}).ok


def test_tool_error_keeps_its_code_and_hint(make, add_tool) -> None:
    add_tool("missing", code="""
from mcp_servers.core.errors import ErrorCode, ToolError
def run(arguments, context):
    raise ToolError(ErrorCode.NOT_FOUND, "Không có phòng D99.", "Hỏi lại tên tòa nhà.")
""")
    outcome = make().call("missing", {})
    text = outcome.mcp_result(500)["content"][0]["text"]
    assert outcome.error.code is ErrorCode.NOT_FOUND
    assert "error_code: NOT_FOUND" in text and "hint: Hỏi lại tên tòa nhà." in text
    assert outcome.http_body()["error"]["error_code"] == "NOT_FOUND"


def test_an_unexpected_error_is_internal_without_trace(make, add_tool) -> None:
    add_tool("boom", code="def run(a, c):\n    raise KeyError('secret-path C:/Users/x')\n")
    outcome = make().call("boom", {})
    text = outcome.mcp_result(500)["content"][0]["text"]
    assert outcome.error.code is ErrorCode.INTERNAL
    assert "secret-path" not in text and "Traceback" not in text and outcome.request_id in text


@pytest.mark.parametrize("code", ["def run(a, c):\n    return {'echo': 5}\n", "def run(a, c):\n    return [1]\n"])
def test_output_is_checked(make, add_tool, code) -> None:
    add_tool("wrong", code=code)
    assert make().call("wrong", {}).error.code is ErrorCode.INTERNAL


def test_a_long_result_goes_to_a_file(make, add_tool, config) -> None:
    add_tool("long", code="def run(a, c):\n    return {'echo': 'á' * 2000}\n")
    outcome = make().call("long", {})
    result = outcome.mcp_result(config.max_output_chars)
    assert outcome.saved and outcome.saved.parent == config.results_dir and outcome.saved.is_file()
    assert result["content"][1]["type"] == "resource_link" and "đã ghi đủ" in result["content"][0]["text"]
    assert len(result["content"][0]["text"]) < config.max_output_chars + 300
    assert result["structuredContent"]["echo"] == "á" * 2000


def test_dry_run_reaches_the_handler(make, add_tool) -> None:
    add_tool("dry", supports_dry_run=True, outputSchema=None, inputSchema={
        "type": "object", "properties": {"dry_run": {"type": "boolean"}}, "additionalProperties": False})
    assert make().call("dry", {"dry_run": True}).structured["dry_run"] is True


def test_async_job(make, add_tool) -> None:
    add_tool("slow", code=SLOW, inputSchema=SLOW_SCHEMA, async_job=True, outputSchema=None)
    executor = make()
    assert executor.call("slow", {"seconds": "x"}).error.code is ErrorCode.INVALID_INPUT  # checked before the job
    outcome = executor.call("slow", {"seconds": 0.1})
    job_id = outcome.structured["job_id"]
    for _ in range(50):
        job = executor.jobs.get(job_id)
        if job.status == "done":
            break
        time.sleep(0.05)
    assert job.as_dict()["result"]["result"] == {"echo": "slow"}


def test_metrics_count_calls(make, add_tool) -> None:
    add_tool("echo")
    executor = make()
    executor.call("echo", {})
    executor.call("echo", {"text": 1})
    calls, _ = executor.metrics.snapshot()
    assert calls == {("echo", "ok"): 1, ("echo", "error"): 1}
