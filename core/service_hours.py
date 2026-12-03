"""Operating-hours and midnight store-closure rules for scheduled scraping."""

from __future__ import annotations

from datetime import datetime, time
import os
import re
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_MIDNIGHT_PRESERVE_WINDOW = "00:00-06:30"

_WINDOW_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")


class StoreClosedError(Exception):
    """Raised when a platform's dark store or service is closed/unserviceable (e.g. midnight)."""


def _norm_platform(platform: str) -> str:
    return re.sub(r"[\s-]+", "_", (platform or "").strip().lower())


def parse_time_window(window_str: str) -> tuple[time, time] | None:
    """Parse an 'HH:MM-HH:MM' window string into (start_time, end_time)."""
    match = _WINDOW_RE.match(window_str or "")
    if not match:
        return None
    sh, sm, eh, em = (int(g) for g in match.groups())
    if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
        return None
    return time(sh, sm), time(eh, em)


def is_time_in_window(current: time, start: time, end: time) -> bool:
    """Return True if current time falls inside [start, end), supporting midnight wrap-around."""
    if start == end:
        return False
    if start < end:
        return start <= current < end
    # Crosses midnight, e.g. 23:30-06:00
    return current >= start or current < end


def _now_ist(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=IST)
    return now.astimezone(IST)


def _parse_platform_closed_map(raw: str) -> dict[str, str]:
    """Parse 'bigbasket:00:00-06:00,flipkart_minutes:23:30-06:00' into a normalized map."""
    mapping: dict[str, str] = {}
    for entry in (raw or "").split(","):
        entry = entry.strip()
        if not entry or ":" not in entry:
            continue
        plat, window = entry.split(":", 1)
        norm = _norm_platform(plat)
        if norm and parse_time_window(window):
            mapping[norm] = window.strip()
    return mapping


def is_platform_closed(platform_key: str, now: datetime | None = None) -> tuple[bool, str | None]:
    """
    Check whether a platform is inside a configured closed/quiet window in IST.

    Configured via optional env vars:
      - QUIET_HOURS: global window like '00:00-06:00' or '23:30-06:00'
      - PLATFORM_CLOSED_HOURS: per-platform overrides like
        'bigbasket:00:00-06:00,flipkart_minutes:23:30-06:00'
    """
    current_time = _now_ist(now).time()
    norm = _norm_platform(platform_key)

    per_platform = _parse_platform_closed_map(os.getenv("PLATFORM_CLOSED_HOURS") or "")
    if norm in per_platform:
        window_str = per_platform[norm]
        parsed = parse_time_window(window_str)
        if parsed and is_time_in_window(current_time, *parsed):
            return True, window_str
        return False, None

    global_window = (os.getenv("QUIET_HOURS") or "").strip()
    if global_window and global_window.lower() not in ("off", "none", "false"):
        parsed = parse_time_window(global_window)
        if parsed and is_time_in_window(current_time, *parsed):
            return True, global_window

    return False, None


def should_preserve_empty_snapshot(now: datetime | None = None) -> bool:
    """
    Return True during midnight/early-morning hours so an empty [] scrape from a
    closed store does not wipe the previous deal snapshot and cause a morning re-alert flood.
    """
    raw = os.getenv("MIDNIGHT_PRESERVE_EMPTY_HOURS")
    if raw is None:
        window_str = DEFAULT_MIDNIGHT_PRESERVE_WINDOW
    else:
        window_str = raw.strip()
        if not window_str or window_str.lower() in ("off", "none", "false"):
            return False

    parsed = parse_time_window(window_str)
    if not parsed:
        return False
    return is_time_in_window(_now_ist(now).time(), *parsed)
