"""tests/conftest.py keeps every test off the owner's real data, sessions and the network."""
import os
import socket

import pytest

from app.core.settings import ROOT
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.custom_skills import skills
from app.skill_runtime.personal_calendar import telegram_calendar
from app.skill_runtime.student_requests import mail_providers


def test_user_skill_folder_is_empty_and_temporary():
    assert skills.SKILL_ROOT != ROOT / "user_skills"
    assert list(skills.SKILL_ROOT.iterdir()) == []


def test_session_files_point_away_from_real_data():
    real = (ROOT / "data").resolve()
    paths = [google_calendar.CLIENT_FILE, google_calendar.TOKEN_FILE, telegram_calendar.TOKEN_FILE,
             telegram_calendar.RECIPIENT_FILE]
    paths += [provider.token_file for provider in mail_providers.PROVIDERS.values()]
    paths += [provider.client_file for provider in mail_providers.PROVIDERS.values()]
    from app.core.models import router as model_router
    paths += [model_router.SETTINGS_FILE, model_router.KEYS_FILE]
    for path in paths:
        assert not path.resolve().is_relative_to(real), path
    assert "TELEGRAM_BOT_TOKEN" not in os.environ


def test_network_connections_outside_loopback_fail():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(RuntimeError, match="network"):
            sock.connect(("93.184.216.34", 443))


def test_loopback_connections_still_work():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=2):
            pass
