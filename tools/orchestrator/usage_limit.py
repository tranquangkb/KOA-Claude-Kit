"""The usage limit of a Claude account: is a failed session about it, and when does it end.

Only the text of a session that FAILED is looked at, so an agent that writes about limits is not taken for one.
Python standard library only.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import zoneinfo

MESSAGE = re.compile(
    r"(?:usage|session|weekly|daily|\d+-hour|opus|sonnet|account)\s+limit\s+(?:was\s+|has been\s+)?reached"
    r"|(?:hit|reached)\s+your\s+(?:[\w-]+\s+){0,3}limit"
    r"|\blimit reached\b.{0,40}\breset", re.I | re.S)
EPOCH = re.compile(r"\|\s*(\d{10})\b")  # "... limit reached|1767312000"
CLOCK = re.compile(
    r"resets?\s+(?:at\s+|on\s+)?(?:(?P<month>[A-Z][a-z]{2})[a-z]*\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<half>[ap]m)?(?:\s*\((?P<zone>[\w/+-]+)\))?", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MARGIN = int(os.environ.get("LIMIT_MARGIN", "60"))  # seconds after the reset
NO_TIME = 30 * 60                    # the text names no usable time: look again after this
LONGEST = dt.timedelta(days=8)       # a weekly limit and one day: a later time was read wrong


def _clock_time(text: str, now: dt.datetime) -> dt.datetime | None:
    m = CLOCK.search(text)
    if not m:
        return None
    try:
        here = now.astimezone(zoneinfo.ZoneInfo(m["zone"]) if m["zone"] else None)
        hour = int(m["hour"])
        if m["half"]:
            hour = hour % 12 + (12 if m["half"].lower() == "pm" else 0)
        at = here.replace(hour=hour, minute=int(m["minute"] or 0), second=0, microsecond=0)
        if m["month"]:
            at = at.replace(month=MONTHS.index(m["month"].lower()) + 1, day=int(m["day"]))
            return at.replace(year=at.year + 1) if at < here - dt.timedelta(days=1) else at
        return at if at > here else at + dt.timedelta(days=1)
    except (ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        return None


def reset_time(text: str, now: float) -> float | None:
    """When work can go on (seconds since 1970), or None when the text is not about a usage limit."""
    if not MESSAGE.search(text or ""):
        return None
    moment = dt.datetime.fromtimestamp(now, dt.timezone.utc)
    epoch = EPOCH.search(text)
    at = dt.datetime.fromtimestamp(int(epoch[1]), dt.timezone.utc) if epoch else _clock_time(text, moment)
    if at and moment - dt.timedelta(minutes=5) <= at <= moment + LONGEST:
        return max(at.timestamp(), now) + MARGIN
    return now + NO_TIME
