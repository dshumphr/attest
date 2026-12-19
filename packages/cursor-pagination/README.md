# cursor-pagination

Cursor pagination as a lazy generator over any cursor-driven source.
Single-threaded, in-process, stdlib only. Tier: `property-tested` — the
completeness/termination invariants are checked over seeded inputs
(`harness.py`, replayed by `harness/run.py`).

```python
from impl import paginate

# Any source that fits the fetch contract (below). Here: a list, with an
# opaque string cursor (the index, formatted — cursors are strings to you).
data = [f"row-{i}" for i in range(2500)]

def fetch(cursor):
    start = 0 if cursor is None else int(cursor)
    chunk = data[start:start + 500]
    end = start + len(chunk)
    return chunk, (str(end) if end < len(data) else None)

for row in paginate(fetch, page_size=500):        # generator — lazy
    process(row)                                   # 5 fetches, 2500 rows,
                                                    # each exactly once

# Stop early: at most max_pages pages are fetched.
head = list(paginate(fetch, page_size=500, max_pages=2))   # -> 1000 rows
```

## The fetch contract

`fetch(cursor: str | None) -> (items: list, next_cursor: str | None)`

- `cursor=None` means "start from the beginning"; you pass whatever
  `next_cursor` the source gave you back, uninterpreted.
- `next_cursor=None` means "exhausted". An **empty page** also ends
  iteration, so sources that signal the end either way both work.
- The source must be *stable* across fetches (see gotchas) and must
  eventually signal the end — a source that always returns a cursor
  loops forever, by design.

## API

| Member | Behavior |
|--------|----------|
| `paginate(fetch, page_size, max_pages=None)` | Returns a generator of items. `page_size >= 1`, `max_pages` `None` or `>= 0`; `ValueError` at call time otherwise (eager, not on first iteration). |
| Termination | Stops when `next_cursor is None`, a page comes back empty, or `max_pages` fetches have happened. |
| Laziness | One page is fetched per iteration step; nothing is buffered beyond the current page. |

## Guarantees (checked by the harness)

- **Completeness:** on a stable source, concatenating the pages reproduces
  the source exactly — every item once, in order, including when
  `n % page_size != 0` (`completeness_no_dupes`, review `r1`: 1000 items,
  page_size 7, seeded shuffle).
- **Exact-multiple boundaries:** when `n % page_size == 0`, the last page
  is full *and* costs no trailing fetch — exactly `n / page_size` fetch
  calls (`exact_multiple_pages`, `r2`).
- **Termination bound:** `<= ceil(n / page_size) + 1` fetch calls for any
  `(n, page_size)`, the bound tight at `n = 0` (`termination_bound`,
  `r3`, a six-pair matrix incl. `n < page_size` and single-page sources).
- **Empty source:** yields nothing for exactly 1 fetch (`empty_source`, `r4`).
- **max_pages:** `k` caps fetch calls at `k` and yields exactly the first
  `min(n, k * page_size)` items, in order; `k = 0` costs zero fetches
  (`max_pages_respected`, `r5`).
- **Invalid args:** `page_size < 1` / `max_pages < 0` raise `ValueError`
  eagerly (`rejects_invalid_args`, `r7`).

**Falsification:** `impl_broken.py` prefetches the next page after a full
one — then forgets to yield it, skipping a page at every boundary. It goes
red on `completeness_no_dupes`, `exact_multiple_pages`,
`termination_bound`, `max_pages_respected`, and `unstable_source`
(5/7 reviews); the gate refuses the package if the broken variant ever
passes everything.

## Gotchas

- **Stable ordering required.** An insert or delete between fetches shifts
  the cursor, so items are skipped or duplicated at boundaries. Review
  `r6` (`unstable_source`) is an expected-*fail* record pinning this: it
  inserts an item after the first full page and the completeness check
  breaks. If a future impl tolerates mutation, the record fires "fixed".
- **`max_pages` truncates silently.** The generator just stops — there is
  no "more remains" signal. If you need to know, count or ask the source.
- **The source must signal the end** (`next_cursor=None` or empty page);
  an always-advancing cursor never terminates the loop.

## Evidence

```
cd /tmp/attest && python3 harness/run.py --only cursor-pagination
```

Envelope (measured, median of 7 runs): 1e6 items through an in-memory
list-slice fetch at page_size 1000 — **~24 ms total, ~24 µs per page,
~24 ns per item**, output equality verified. On `archdesk`, CPython 3.14.7.
