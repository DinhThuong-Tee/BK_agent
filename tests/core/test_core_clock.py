"""The old clock patch point continues to drive calendar task mixins."""

from datetime import datetime
from unittest.mock import patch

from app.core.tasks import task_agent as chat_tasks
from app.core.tasks import helpers as task_helpers
from app.skill_runtime.personal_calendar import task_calendar
from app.core import clock


def test_timezone_alias_and_local_clock():
    assert task_calendar.LOCAL_TZ is clock.LOCAL_TZ
    assert chat_tasks.now_local().tzinfo is clock.LOCAL_TZ


def test_chat_tasks_clock_patch_reaches_extracted_mixins():
    marker = datetime(2099, 1, 1, tzinfo=clock.LOCAL_TZ)
    with patch.object(chat_tasks, "now_local", return_value=marker):
        assert task_helpers.now_local() is marker
        assert task_calendar.now_local() is marker
