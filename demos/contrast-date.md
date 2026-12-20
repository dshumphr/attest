# Contrast demo: re-derivation vs registry — `date-duration-parse`

Two transcripts of the same task — *"parse strict ISO dates and d/h/m
durations, with exact string inverses"* — in the same registry. One
session rebuilds it from scratch; the other consults. Same problem,
different ledger.

## Part A — without the registry

*Session: "Strict date parsing plus durations. I'll just write it — a
regex and some arithmetic."*

A regex and some arithmetic. Sure. Here is what the session writes:

```python
"""Strict ISO date parsing + d/h/m duration parsing. Stdlib only.

parse_date/format_date -> strict YYYY-MM-DD <-> canonical padded str.
parse_duration/duration_to_string -> total minutes <-> greedy d/h/m
composite. In durations, 'm' = MINUTES, not months.
"""
import re
from datetime import date

_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\Z")
# Canonical order d-then-h-then-m; each part optional, at least one required.
_DUR_RE = re.compile(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?\Z")


def parse_date(s):
    """Strict ISO date or ValueError.

    TRAP #1: the regex is the SHAPE, not the calendar. \d{2} matches
    2026-02-30 and 2026-13-01 as happily as 2026-12-19 — regex-only
    validation is the plausible wrong answer here (this very package
    ships it as impl_broken.py: 30-day months, no leap rules, everything
    silently accepted).
    """
    mt = _DATE_RE.fullmatch(s)
    if mt is None:
        raise ValueError(f"not strict ISO YYYY-MM-DD: {s!r}")
    y, mo, d = int(mt.group(1)), int(mt.group(2)), int(mt.group(3))
    # TRAP #2: date() runs the real calendar — days-per-month AND the
    # leap rules, century included: 2000-02-29 parses (divisible by 400),
    # 1900-02-29 and 2100-02-29 raise (divisible by 100, not 400). One
    # stdlib constructor replaces the whole month-length table.
    return date(y, mo, d)


def format_date(d):
    """Canonical zero-padded YYYY-MM-DD.

    TRAP #3: the round-trip identity format_date(parse_date(s)) == s
    holds for the CANONICAL form only — '2026-1-3' never round-trips,
    because format_date always emits the zero-padded form. Padding is
    not cosmetic; it is the identity's domain.
    """
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def parse_duration(s):
    """Duration composite -> total minutes (int).

    TRAP #4: in d/h/m, 'm' is MINUTES, not months. A month is 28-31
    days, so a month duration needs a reference date and is out of
    scope by design: parse_duration('2mo') raises instead of guessing.
    """
    mt = _DUR_RE.fullmatch(s)
    if mt is None or not s:
        raise ValueError(f"not a duration (d/h/m composites only): {s!r}")
    d = int(mt.group(1) or 0)
    h = int(mt.group(2) or 0)
    m = int(mt.group(3) or 0)
    return d * 1440 + h * 60 + m   # integer minutes; no float drift, ever


def duration_to_string(minutes):
    """Canonical greedy composite: 5040 -> '3d12h', 0 -> '0m'. Inverse:
    parse_duration(duration_to_string(n)) == n for every n >= 0.
    """
    if minutes < 0:
        raise ValueError(f"negative duration: {minutes}")
    d, rem = divmod(minutes, 1440)
    h, m = divmod(rem, 60)
    out = ""
    if d:
        out += f"{d}d"
    if h:
        out += f"{h}h"
    if m or not out:            # 0 must render as '0m', never ''
        out += f"{m}m"
    return out
```

All four traps are annotated here — but annotations don't run. Keep the
regex, drop the `date(y, mo, d)` construction, approximate months at 30
days, and `2026-02-30`, `2026-13-01`, `2100-02-29` all pass silently,
mapped to wrong dates. That exact code ships as this package's
`impl_broken.py`.

So the session writes the tests that would catch them, from memory:

```python
def _raises(fn):
    try:
        fn()
        return False
    except ValueError:
        return True


def test_calendar_and_leap_rules():
    assert parse_date("2024-02-29") == date(2024, 2, 29)
    assert parse_date("2000-02-29") == date(2000, 2, 29)   # div by 400: leap
    for bad in ["2023-02-29", "1900-02-29", "2100-02-29",  # div 100, not 400
                "2026-02-30", "2026-13-01", "2026-2-3", "", "today"]:
        assert _raises(lambda s=bad: parse_date(s)), bad


def test_duration_units_and_inverses():
    assert parse_duration("3d12h") == 5040 and parse_duration("90m") == 90
    assert _raises(lambda: parse_duration("2mo"))     # minutes, not months
    assert _raises(lambda: parse_duration("12h3d"))   # canonical order only
    assert duration_to_string(5040) == "3d12h"
    assert parse_duration(duration_to_string(90)) == 90
```

*Self-review pass: "what about `duration_to_string(0)` — empty string or
`'0m'`?"* — more probes, more minutes; strictness is only as trustworthy
as that afternoon's attention.

**Cost of Part A:** 77 lines above, plus 22 lines of tests, plus a
silent-failure surface — one deleted line from `impl_broken.py`, and the
regex never knows.

## Part B — with the registry

*Same session, same goal.*

**Step 1 — does this guarantee already exist?** Stage-one search on the
registry's search surface:

```console
$ cd /home/danh/src/attest && grep -n -A5 '"name": "date-duration-parse"' index.json
17:      "name": "date-duration-parse",
18-      "version": "0.1.0",
19-      "guarantee_version": 1,
20-      "tier": "tested",
21:      "summary": "Strict ISO date parsing (YYYY-MM-DD, zero-padded, calendar- and leap-valid) plus d/h/m duration parsing to total minutes, with canonical string inverses. Naive dates only; in durations m = MINUTES.",
22-      "scope_applies": "naive calendar dates and datetimes' .date() part; durations as d/h/m composites summed in minutes; canonical zero-padded round-trips",
```

One hit-set, one package. **Step 2 — read the manifest**
(`packages/date-duration-parse/manifest.json`), verbatim:

- **tier:** `"tier": "tested"` — per `spec/taxonomy.md`, tier 1: an
  example-based suite, shipped and run in the harness; falsified by *any
  example breaks*.
- **a contract** (the round-trip identity — `c1` and `c3` carry the input
  requirements and the duration inverses; all three `"checked": "harness"`):
  `{"id": "c2", "kind": "ensures", "text": "parse_date(format_date(d)) == d for every datetime.date d; format_date(parse_date(s)) == s for every canonical s", "checked": "harness"}`
- **envelope:** `"p50 ~1.6 us, p99 ~1.8 us combined (parse_date alone p50 ~0.8 us / p99 ~1.3 us; parse_duration alone p50 ~0.8 us / p99 ~0.9 us)"`
  on workload `"1e5 parses over rotating corpora: 1000 seeded random valid ISO dates, 7 duration composites; perf_counter_ns timing, warmed"`, measured on `"archdesk, CPython 3.14.7"`, 2026-12-19.
- **scope.not:** `"timezones or instants; month/year durations (need a reference date); loose or localized date formats; negative durations; datetimes with times"`
- **gotchas** — all five recorded verbatim; the two that bite first:
  1. `"In durations 'm' is MINUTES, not months: parse_duration('2mo') raises — months need a reference date (28-31 days) so they are out of scope by design"`
  2. `"2100 is not a leap year (divisible by 100 but not 400): '2100-02-29' raises — surprising but correct; '2000-02-29' parses"`

That is the entire cost of trust: 37 lines of JSON, no impl read. Every
trap Part A had to annotate is recorded here as negative knowledge —
including the two a runtime bug would have found the hard way: `m` =
minutes, and 2100 not being a leap year.

**Step 3 — run the gate, don't trust the manifest:**

```console
$ cd /home/danh/src/attest && python3 harness/run.py --only date-duration-parse
OK  date-duration-parse    v0.1.0 gv1  tier=tested           reviews=8  fresh=8 stale=0  5/8 red on broken
gate: 1/1 packages green
```

Eight fresh reviews replayed to their recorded results, and `5/8 red on
broken` is *falsification parity*: `impl_broken.py` is Part A's TRAP #1
left in — regex-only validation, 30-day months, no leap rules — and it
goes red on `r1`'s `roundtrip_dates`, `r2`'s `invalid_rejection` (six
probes: Feb 30, month 13, non-leap Feb 29, unpadded, empty, non-date
word) and `r5`'s `leap_year_specific` (`2100-02-29` and `1900-02-29` must
raise). `r7`/`r8` fail *by design* — gotcha records for deliberately
missing capabilities. A harness that cannot go red is a harness nobody
trusts.

**Step 4 — use it.** The whole integration:

```python
from impl import parse_date, format_date, parse_duration, duration_to_string

assert format_date(parse_date("2024-02-29")) == "2024-02-29"    # leap day, exact round-trip
assert parse_duration("3d12h") == 5040                           # total minutes
assert duration_to_string(parse_duration("1h30m")) == "1h30m"   # canonical inverse
```

**Step 5 — leave a review.** The session's rejection list from its own
Part A tests — plus one probe it added after writing them (`2100-02-29`) —
goes into `reviews.jsonl` as one JSONL line:

```jsonl
{"id": "r9", "author": "omp:session-2026-12-19-contrast-demo", "pinned": "0.1.0", "workload": {"shape": "rejection list from the session's own re-derivation tests, plus a century non-leap probe", "note": "deterministic; shape-not-content"}, "check": "invalid_rejection", "params": {"corpus": ["2026-02-30", "2026-13-01", "2023-02-29", "2100-02-29", "2026-2-3", "", "today"]}, "expected": "pass", "note": "usage smoke: every non-canonical or calendar-invalid probe raises ValueError"}
```

(Replayed green against `impl.py` before being shown.)

## Part C — the cost ledger

| | Part A — re-derivation | Part B — registry |
|---|---|---|
| First move | Open a blank file | `grep -n date index.json` → one package |
| Lines written | 77 (parser) + 22 (tests) | 5 (integration) + 1 (review JSONL line) |
| Tests | Hand-rolled; coverage = what the author thought to test | Replayed evidence: 8 reviews — seeded round-trips, rejection corpora, canonical pairs, named leap edges |
| Verification | Self-reviewed; four traps annotated, all four avoided by *attention* | Gate-green: 8/8 fresh replays + falsification parity (5/8 red on broken) |
| Persistence | Session ends, knowledge goes with it | Gotchas persist — `2100 is not a leap year`, `m = minutes` outlive the scrollback; `r7`/`r8` keep failing *by design* |

**Compounding.** The `r9` line from Part B does not just serve this
session: it joins `r1`–`r8` in `reviews.jsonl`, and every future
`python3 harness/run.py` replays it. Each session's usage becomes the
next session's pooled test — evidence accumulates in the registry, not in
somebody's scrollback.

Libraries are trust you don't have to rebuild — and traps recorded once
are traps no future session has to re-rediscover.