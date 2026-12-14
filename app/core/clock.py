"""Shared local timezone and clock source for calendar operations.

The one place that names the timezone: Vietnam keeps UTC+7 all year (no daylight saving), so the fixed offset and the
IANA name always agree. ``app/contracts/schedule.py`` (a lower layer) repeats the name; a test keeps them equal.
"""

from datetime import datetime, timedelta, timezone

LOCAL_TZ_NAME = "Asia/Ho_Chi_Minh"
LOCAL_UTC_OFFSET = "+07:00"
LOCAL_TZ = timezone(timedelta(hours=7))


def now_local():
    return datetime.now(LOCAL_TZ)
