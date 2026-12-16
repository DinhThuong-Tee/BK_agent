"""The desktop app's start stays fast (goal 18, scripts/measure_desktop_startup.py): importing ``app.main`` neither
imports the OpenAI SDK, httpx or requests nor builds the BM25 index of the regulations; each happens on first use (the
index in the app's warm-up thread). The lazy pieces behave as the eager ones did."""
from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

from app.core.models import llm
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever

ROOT = Path(__file__).resolve().parents[2]

PROBE = """
import sys
import app.main
from app.skill_runtime.student_qa.runtime_service import service
print([name for name in ("openai", "httpx", "requests") if name in sys.modules], "_built" in vars(service.linear))
"""


def test_importing_the_app_loads_no_http_client_library_nor_the_regulation_index():
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", PROBE], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", timeout=300)
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.split() == ["[]", "False"]


def corpus(folder: Path) -> Path:
    (folder / "kb_01_hoc_vu__qd1_01.md").write_text(
        "## Điều 6. Bảo lưu\n\nSinh viên được nghỉ học tạm thời và bảo lưu kết quả học tập tối đa hai học kỳ.\n\n"
        "## Điều 7. Thôi học\n\nSinh viên bị buộc thôi học khi có điểm trung bình tích lũy dưới mức cảnh báo.\n",
        encoding="utf-8")
    return folder


def test_the_index_is_built_once_on_first_use_and_matches_an_eager_build(tmp_path):
    folder = corpus(tmp_path)
    lazy = LinearGraphRetriever(folder)
    assert "_built" not in vars(lazy) and "passages" not in vars(lazy)
    with patch.object(LinearGraphRetriever, "_build", autospec=True, side_effect=LinearGraphRetriever._build) as build:
        threads = [threading.Thread(target=lambda: lazy.search("bảo lưu", 3)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert build.call_count == 1
    eager = LinearGraphRetriever(folder)
    eager.ensure_built()
    assert [p.id for p in lazy.passages] == [p.id for p in eager.passages]
    assert lazy.document_frequency == eager.document_frequency
    assert [hit.passage.id for hit in lazy.search("bảo lưu", 3)] == [hit.passage.id for hit in eager.search("bảo lưu", 3)]


def test_a_missing_attribute_is_still_an_attribute_error(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    assert not hasattr(retriever, "no_such_index_part")
    assert not hasattr(retriever, "_private_missing")
    assert hasattr(retriever, "passages")


def test_the_lazy_openai_stands_for_the_sdk_class_until_a_test_replaces_it():
    import openai

    assert llm._openai() is llm.OPENAI is llm._REAL_OPENAI
    fake = object()
    with patch("openai.OpenAI", fake):
        assert llm._openai() is fake  # a test's fake is used as before, never cached or routed
    client = llm.OPENAI(api_key="test", base_url="http://127.0.0.1:9", max_retries=0)
    assert type(client) is openai.OpenAI


def test_the_telegram_module_still_offers_httpx_for_tests_to_patch():
    import httpx
    from app.skill_runtime.personal_calendar import telegram_calendar

    assert telegram_calendar.httpx is httpx


def test_mail_providers_reach_requests_through_the_lazy_name():
    import requests
    from app.skill_runtime.student_requests import mail_providers

    assert mail_providers.http.post is requests.post
    assert mail_providers._requests() is requests
