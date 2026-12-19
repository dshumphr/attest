"""Strict ISO date parsing and d/h/m duration parsing. Stdlib only.

Dates:   parse_date(s)  -> datetime.date, strict YYYY-MM-DD, calendar-valid.
         format_date(d) -> canonical zero-padded str; exact inverse pair.
Durations (m means MINUTES, not months):
         parse_duration(s)       -> total minutes (int), e.g. "3d12h" -> 5040
         duration_to_string(min) -> canonical greedy composite, e.g. 5040 -> "3d12h"
"""
import re
from datetime import date

_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\Z")
# Canonical order d-then-h-then-m, each component optional; at least one required.
_DUR_RE = re.compile(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?\Z")


def parse_date(s: str) -> date:
    """Parse a strict ISO date. Raises ValueError unless s is exactly
    zero-padded YYYY-MM-DD and calendar-valid (2026-02-30, 2026-13-01,
    2023-02-29 and 2100-02-29 all raise; 2024-02-29 parses)."""
    mt = _DATE_RE.fullmatch(s)
    if mt is None:
        raise ValueError(f"not strict ISO YYYY-MM-DD: {s!r}")
    y, mo, d = int(mt.group(1)), int(mt.group(2)), int(mt.group(3))
    return date(y, mo, d)  # date() enforces calendar + leap rules


def format_date(d: date) -> str:
    """Canonical zero-padded YYYY-MM-DD. Inverse of parse_date:
    format_date(parse_date(s)) == s for every canonical s."""
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def parse_duration(s: str) -> int:
    """Parse a duration composite into total minutes.

    Units: d = days (1440 min), h = hours (60 min), m = MINUTES.
    At least one component required; components must appear in canonical
    order d then h then m. Raises ValueError on bad unit chars, unknown
    order, negative signs, or the empty string."""
    mt = _DUR_RE.fullmatch(s)
    if mt is None or not s:
        raise ValueError(f"not a duration (d/h/m composites only): {s!r}")
    d = int(mt.group(1) or 0)
    h = int(mt.group(2) or 0)
    m = int(mt.group(3) or 0)
    return d * 1440 + h * 60 + m


def duration_to_string(minutes: int) -> str:
    """Canonical greedy composite for a non-negative minute count.
    Always emits at least one component: 5040 -> '3d12h', 90 -> '1h30m',
    0 -> '0m'. Inverse: parse_duration(duration_to_string(n)) == n."""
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
