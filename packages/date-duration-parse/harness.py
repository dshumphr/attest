"""Harness checks for date-duration-parse.

Contract (spec/review.md): every check is (impl, params) -> None;
pass = return, fail = raise. Deterministic under fixed params; the impl
always arrives via the `impl` argument, never an import.
"""
import random
from datetime import date, timedelta

_DATE_MIN = date(1, 1, 1)
_DATE_MAX = date(9999, 12, 31)
_SPAN = (_DATE_MAX - _DATE_MIN).days


def _roundtrip_dates(impl, params):
    """parse_date(format_date(d)) == d for n seeded random valid dates."""
    rng = random.Random(params["seed"])
    for _ in range(params["n"]):
        d = _DATE_MIN + timedelta(days=rng.randrange(_SPAN + 1))
        got = impl.parse_date(impl.format_date(d))
        if got != d:
            raise AssertionError(f"roundtrip failed for {d}: got {got}")


def _invalid_rejection(impl, params):
    """Every corpus string must raise ValueError from parse_date."""
    for s in params["corpus"]:
        try:
            got = impl.parse_date(s)
        except ValueError:
            continue
        raise AssertionError(f"parse_date({s!r}) accepted, returned {got}")


def _duration_units(impl, params):
    """accept: [string, minutes] pairs; reject: strings that must raise."""
    for s, expected in params["accept"]:
        got = impl.parse_duration(s)
        if got != expected:
            raise AssertionError(f"parse_duration({s!r}) = {got}, want {expected}")
    for s in params["reject"]:
        try:
            got = impl.parse_duration(s)
        except ValueError:
            continue
        raise AssertionError(f"parse_duration({s!r}) accepted, returned {got}")


def _duration_roundtrip(impl, params):
    """Fixed canonical pairs + seeded random identities both directions."""
    for minutes, canonical in params["canonical"]:
        got = impl.duration_to_string(minutes)
        if got != canonical:
            raise AssertionError(f"duration_to_string({minutes}) = {got!r}, want {canonical!r}")
    rng = random.Random(params["seed"])
    for _ in range(params["random_n"]):
        n = rng.randrange(0, 10 ** 7)
        s = impl.duration_to_string(n)
        if impl.parse_duration(s) != n:
            raise AssertionError(f"parse_duration(duration_to_string({n})) != {n}")
        if impl.duration_to_string(impl.parse_duration(s)) != s:
            raise AssertionError(f"duration string not canonical-fixed: {s!r}")


def _leap_year_specific(impl, params):
    """Named leap-year edge dates: valid list parses, invalid list raises."""
    for s in params["valid"]:
        impl.parse_date(s)
    for s in params["invalid"]:
        try:
            got = impl.parse_date(s)
        except ValueError:
            continue
        raise AssertionError(f"parse_date({s!r}) accepted, returned {got}")


def _duration_sum(impl, params):
    """Additivity: sum of part minutes == composite minutes."""
    total = impl.parse_duration(params["total"])
    parts = sum(impl.parse_duration(p) for p in params["parts"])
    if parts != total:
        raise AssertionError(f"parse sum {'+'.join(params['parts'])} = {parts}, total = {total}")


# --- gotcha checks: expected-fail reviews; the capability is missing ---

def _month_units(impl, params):
    """Requires a month unit. Months need a reference date (28-31 days),
    so '2mo' is unsupported — this raises on the real impl by design."""
    got = impl.parse_duration(params["s"])
    if got != params["expected_minutes"]:
        raise AssertionError(f"parse_duration({params['s']!r}) = {got}, want {params['expected_minutes']}")


def _tz_aware(impl, params):
    """Requires timezone-aware parsing. Timestamp-ish input raises on the
    real impl by design — this package deals in naive dates only."""
    d = impl.parse_date(params["s"])
    if getattr(d, "tzinfo", None) is None:
        raise AssertionError(f"parse_date({params['s']!r}) returned a naive date; tz support missing")


CHECKS = {
    "roundtrip_dates": _roundtrip_dates,
    "invalid_rejection": _invalid_rejection,
    "duration_units": _duration_units,
    "duration_roundtrip": _duration_roundtrip,
    "leap_year_specific": _leap_year_specific,
    "duration_sum": _duration_sum,
    "month_units": _month_units,
    "tz_aware": _tz_aware,
}
