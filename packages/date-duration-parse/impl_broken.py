"""Broken variant: regex-only date validation.

The shape looks right — strict YYYY-MM-DD pattern, zero-padded — but no
calendar or leap-year rules run: months are approximated as 30 days, so
2026-02-30, 2026-13-01, 2023-02-29 and 2100-02-29 are all silently
accepted (and mapped to wrong dates). Durations match the real impl.
"""
import re
from datetime import date, timedelta

_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\Z")
_DUR_RE = re.compile(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?\Z")


def parse_date(s: str) -> date:
    mt = _DATE_RE.fullmatch(s)
    if mt is None:
        raise ValueError(f"not strict ISO YYYY-MM-DD: {s!r}")
    y, mo, d = int(mt.group(1)), int(mt.group(2)), int(mt.group(3))
    # Plausible but wrong: 30-day months, no leap rules, no year boundary check.
    return date(y, 1, 1) + timedelta(days=(mo - 1) * 30 + (d - 1))


def format_date(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def parse_duration(s: str) -> int:
    mt = _DUR_RE.fullmatch(s)
    if mt is None or not s:
        raise ValueError(f"not a duration (d/h/m composites only): {s!r}")
    d = int(mt.group(1) or 0)
    h = int(mt.group(2) or 0)
    m = int(mt.group(3) or 0)
    return d * 1440 + h * 60 + m


def duration_to_string(minutes: int) -> str:
    if minutes < 0:
        raise ValueError(f"negative duration: {minutes}")
    d, rem = divmod(minutes, 1440)
    h, m = divmod(rem, 60)
    out = ""
    if d:
        out += f"{d}d"
    if h:
        out += f"{h}h"
    if m or not out:
        out += f"{m}m"
    return out
