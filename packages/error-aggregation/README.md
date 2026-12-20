# error-aggregation

Fold a stream of exceptions into grouped, reportable data. When a job
throws 500 times, you do not want 500 tracebacks — you want
"483 × TimeoutError, 12 × KeyError, 5 × OSError" with the first
occurrence of each still carrying its traceback. Single-threaded,
in-process, stdlib only. Tier: `property-tested` — the partition/order/
identity invariants are checked over seeded inputs (`harness.py`,
replayed by `harness/run.py`).

```python
from impl import AggregatedErrors, aggregate

# Collect errors however they come: a list, a generator, an event feed.
errors = collect_everything_that_threw()

agg = AggregatedErrors.from_stream(errors)          # default: group by type
# equivalently: agg = aggregate(errors)

print(agg.total)             # 500 — every error counted exactly once
for g in agg.groups:         # first-seen order
    print(g.key, g.count, g.first_seen)
print(agg.to_report())
# 483 × TimeoutError: upstream did not answer in time
#  12 × KeyError: 'user_id'
#   5 × OSError: [Errno 28] No space left on device

# Group by something else: any callable exc -> hashable key.
agg = aggregate(errors, grouper=lambda e: str(e).split(":")[0])
```

## API

| Member | Behavior |
|--------|----------|
| `AggregatedErrors.from_stream(errors, grouper=None)` | Consumes the iterable once, left to right. `grouper`: callable `exc -> hashable`; default groups by `type(exc)`. |
| `aggregate(errors, grouper=None)` | Convenience wrapper for `from_stream`. |
| `agg.groups` | List of `ErrorGroup` in first-seen order. Each has `.key`, `.count`, `.first_seen` (0-based stream position), `.exc` (the FIRST instance raised for that key — traceback included). |
| `agg.total` | Sum of counts; equals the stream length. |
| `agg.to_report()` | Deterministic text: one `"<N> × <Key>: <first message>"` line per group, first-seen order. Empty stream → `""`, no crash. |

## Guarantees (checked by the harness)

- **Groups property (partition):** every error lands in exactly one
  group — keys are unique, per-key counts are exact, and
  `sum(count) == total == n` (`completeness_one_group_each`, review
  `r1`: 500 seeded errors over 4 types; `seeded_fuzz`, `r6`).
- **First-seen order:** groups come out ordered by first occurrence —
  not alphabetically, not by count — with correct `first_seen`
  positions, verified against a recorded oracle that the check
  re-derives from the seeded stream (`first_seen_order`, `r2`).
- **First-instance retention:** `group.exc` *is* the first instance
  raised for its key, by identity, so its `__traceback__` survives
  (`first_instance_retained`, `r3`).
- **Custom groupers:** any callable key function partitions the stream
  the same way — message-prefix grouping verified end to end, including
  report labels (`custom_grouper`, `r4`).
- **Empty stream:** no groups, total 0, empty report, no crash
  (`empty_stream`, `r5`); random streams × random groupers, including
  `n = 0`, hold all invariants (`seeded_fuzz`, `r6`).

Envelope: aggregating 1e5 pre-raised exceptions costs ~11 ms p50
(median of 7 runs); raising the 1e5 exceptions in the first place
(~265 ms) dominates — the aggregation itself is ~110 ns per error.

## Gotchas

1. **Only the first instance per group keeps a reachable traceback.**
   Later instances are counted and dropped; `group.exc.__traceback__`
   is the sole survivor. Review `r7` (`trace_retention_all`) is an
   expected-*fail* gotcha record pinning this — it goes "fixed" if a
   future version retains every traceback.
2. **The default key is `type(exc)`, not the message.** Every
   `ValueError` collapses into one group no matter how different the
   messages are. Pass `grouper=lambda e: str(e)` (or
   `lambda e: (type(e), str(e))`) when messages must separate.
3. **Order is first-seen**, not alphabetical and not by count. The
   report follows the stream; sort the lines yourself for presentation.

## Falsification

`impl_broken.py` is the plausible-but-wrong sibling: it groups by
message text, dedupes later duplicates away (so `sum(count) < n`), and
sorts groups alphabetically. Six of the seven fresh reviews go red
against it (`harness/run.py` requires ≥ 1).
