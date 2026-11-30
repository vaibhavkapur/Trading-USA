"""The execution fixture admits only its explicitly represented equity sessions."""

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from .common import HOME

CALENDAR = json.loads((HOME / "config/equity-sessions.json").read_text())


def open_at(ms):
    local = datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(
        ZoneInfo(CALENDAR["timezone"])
    )
    hours = CALENDAR["sessions"].get(local.date().isoformat())
    return bool(hours and hours[0] <= local.strftime("%H:%M") < hours[1])
