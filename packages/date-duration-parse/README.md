# date-duration-parse

Strict ISO date parsing and `d`/`h`/`m` duration parsing, with canonical
string inverses in both directions. Stdlib only, naive dates only.

```python
from impl import parse_date, format_date, parse_duration, duration_to_string

parse_date("2024-02-29")        # datetime.date(2024, 2, 29)  — leap day OK
format_date(parse_date("2026-12-19"))   # "2026-12-19" — exact round-trip

parse_duration("3d12h")         # 5040   (total minutes)
parse_duration("90m")           # 90     — m is MINUTES, not months
parse_duration("1h30m")         # 90
duration_to_string(5040)        # "3d12h" — canonical greedy composite
```

## Guarantees (harness-checked)

- **Strict ISO dates.** `parse_date` accepts exactly zero-padded
  `YYYY-MM-DD` and only calendar-valid days. `2024-02-29` parses;
  `2026-02-30`, `2026-13-01`, `2023-02-29`, `2026-2-3`, `""`, `"today"`
  all raise `ValueError`. Century rules are exact: `2000-02-29` parses,
  `1900-02-29` and `2100-02-29` raise.
- **Round-trip identity.** `parse_date(format_date(d)) == d` for every
  date, and `format_date(parse_date(s)) == s` for every canonical `s`.
- **Duration arithmetic is exact and additive.**
  `parse_duration("3d") + parse_duration("12h") == parse_duration("3d12h")`.
  At least one component required; non-negative only.
- **Canonical formatting inverse.** `duration_to_string` emits the greedy
  composite (`5040 -> "3d12h"`, `90 -> "1h30m"`, `0 -> "0m"`), and
  `parse_duration(duration_to_string(n)) == n` for every `n >= 0`.

All of the above are replayed by `harness.py` against `reviews.jsonl`;
the broken variant (`impl_broken.py` — regex-only validation with 30-day
months and no leap rules) goes red on the calendar checks, which is what
makes the green meaningful.

## Gotchas

- **`m` means minutes, not months.** `parse_duration("2mo")` raises.
  Months need a reference date (February is 28–31 days), so month
  durations are out of scope by design — anchor to a date first, then
  pick calendar months explicitly.
- **No timezone handling.** Naive dates only; `"2026-12-19T10:00:00Z"`
  raises. Parse timestamps with `datetime.fromisoformat` and take `.date()`.
- **Round-trips hold for canonical form only.** `format_date` always
  emits zero-padded `YYYY-MM-DD`, so `"2026-1-3"` does not parse. If
  input may be unpadded, normalize before parsing.
- **2100 is not a leap year.** Divisible by 100 but not 400 — surprising,
  but correct Gregorian. `2100-02-29` raises; `2000-02-29` parses.
- **Component order is canonical.** Durations must appear d-then-h-then-m:
  `"12h3d"` raises even though some libraries accept it.
- **Non-canonical duration strings round-trip lossily.** `"90m"` parses to
  `90`, but `duration_to_string(90)` is `"1h30m"`. The identity holds for
  canonical strings only.

## Envelope

Measured on archdesk, CPython 3.14.7, 2026-12-19: 1e5 parses over
rotating corpora (1000 seeded random valid dates, 7 duration composites),
warmed, `perf_counter_ns` timing.

| Operation | p50 | p99 |
|---|---|---|
| `parse_date` | ~0.8 us | ~1.3 us |
| `parse_duration` | ~0.8 us | ~0.9 us |
| one date + one duration | ~1.6 us | ~1.8 us |

## Scope

**Applies:** naive calendar dates and the `.date()` part of datetimes;
durations as `d`/`h`/`m` composites summed in minutes; canonical
zero-padded round-trips.

**Not:** timezones or instants; month/year durations; loose or localized
formats (`"12/19/2026"`, `"today"`); negative durations; datetimes with
times.

## Files

| File | Role |
|---|---|
| `impl.py` | The implementation (entry). |
| `impl_broken.py` | Falsification variant: regex-only dates, 30-day months. |
| `harness.py` | The `CHECKS` registry the gate replays. |
| `reviews.jsonl` | Runnable review records (6 pass, 2 gotcha-fail). |
| `manifest.json` | The trust artifact. |
