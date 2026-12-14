"""run_local.configure_logging never writes the Telegram bot token (or other bearer tokens) to logs/app.log."""
import logging

import httpx
import pytest

import run_local

TOKEN = "123456789:AAH" + "x" * 32


@pytest.fixture
def configured(tmp_path):
    root = logging.getLogger()
    saved = (root.level, root.handlers[:])
    levels = {name: logging.getLogger(name).level for name in ("httpx", "httpcore")}
    run_local.configure_logging(tmp_path)
    yield tmp_path / "app.log"
    for handler in root.handlers:
        handler.close()
    root.handlers[:] = saved[1]
    root.setLevel(saved[0])
    for name, level in levels.items():
        logging.getLogger(name).setLevel(level)


def _flush():
    for handler in logging.getLogger().handlers:
        handler.flush()


def test_a_real_httpx_request_to_telegram_leaves_no_token_in_the_log(configured):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True, "result": {}}))
    with httpx.Client(transport=transport) as client:
        client.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", json={})
    _flush()
    assert TOKEN not in configured.read_text(encoding="utf-8")


def test_a_token_in_any_log_message_is_masked(configured):
    logging.getLogger("app.anything").warning("failed POST https://api.telegram.org/bot%s/getMe", TOKEN)
    logging.getLogger("app.anything").warning("Authorization: Bearer abc.def-ghi and access_token=zzz123")
    _flush()
    text = configured.read_text(encoding="utf-8")
    assert TOKEN not in text and "bot[token đã che]/getMe" in text
    assert "abc.def-ghi" not in text and "zzz123" not in text
