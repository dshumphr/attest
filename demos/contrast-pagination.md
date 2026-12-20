# Contrast demo: re-derivation vs registry — `cursor-pagination`

Two transcripts of the same task — *"I need to page through a big source:
cursor pagination, one page at a time, lazily"* — in the same registry. One
session rebuilds it from scratch; the other consults. Same problem,
different ledger.

## Part A — without the registry

*Session: "Cursor pagination. That's a while-loop and a cursor. Minutes."*

It never is. Here is what the session writes:

```python
"""Cursor pagination over a cursor-driven source, lazily.

The fetch contract I'm building on:
    fetch(cursor) -> (items, next_cursor)
`cursor=None` means "from the start"; `next_cursor=None` means
"exhausted"; an empty page also ends iteration.
"""


def paginate(fetch, page_size, max_pages=None):
    """Yield items from a cursor-driven source, one page per step."""
    if page_size < 1:
        raise ValueError(f"page_size must be >= 1, got {page_size!r}")
    if max_pages is not None and max_pages < 0:
        raise ValueError(f"max_pages must be None or >= 0, got {max_pages!r}")
    return _iterate(fetch, page_size, max_pages)


def _iterate(fetch, page_size, max_pages):
    # TRAP #1 (cursor threading): the cursor is the ONLY state that
    # survives between pages. Whatever fetch() handed back goes back
    # in, uninterpreted. Decode it, re-encode it, or "fix" it and the
    # next page silently becomes a different page.
    cursor = None
    pages = 0
    while max_pages is None or pages < max_pages:
        # TRAP #3 (silent truncation): when max_pages fires, we just
        # ... stop. No "more remains" signal, no flag. The caller
        # must count pages or ask the source itself.
        items, cursor = fetch(cursor)
        pages += 1
        if not items:
            return                       # end signal #1: empty page
        yield from items
        # TRAP #2 (page boundary): termination must be the source's
        # own signal (cursor is None), NOT a size heuristic. "Short
        # page means last page" breaks on exact multiples (n %
        # page_size == 0), and prefetching after a FULL page "to stay
        # ahead" — then yielding the wrong page at the next boundary —
        # is how a whole page of items gets skipped or duplicated.
        if cursor is None:
            return                       # end signal #2: cursor None
```

All three traps are annotated here — but annotations don't run. The classic
failure is shipping the unannotated version: an eager prefetch after a full
page whose items are never yielded (a page of gaps at every boundary), or a
short-page exit that costs a trailing probe fetch on every exact multiple.
Both compile. Both pass every test that doesn't think to look.

So the session writes the tests that would catch them, from memory:

```python
def _cursor_fetch(data, page_size):
    """List-backed cursor fetch over `data`; counts fetch calls."""
    def fetch(cursor):
        start = 0 if cursor is None else cursor
        chunk = data[start:start + page_size]
        nxt = start + len(chunk)
        fetch.calls.append(nxt)
        return chunk, (nxt if nxt < len(data) else None)
    fetch.calls = []
    return fetch


def test_not_an_exact_multiple():
    data = list(range(257))                     # 257 % 13 == 10
    f = _cursor_fetch(data, 13)
    assert list(paginate(f, 13)) == data        # every item, once, in order
    assert len(f.calls) == 20                   # ceil(257/13) — no 21st probe


def test_exact_multiple_no_trailing_fetch():
    data = list(range(100))                     # 100 % 10 == 0
    f = _cursor_fetch(data, 10)
    assert list(paginate(f, 10)) == data
    assert len(f.calls) == 10                   # exactly n/page_size, no 11th


def test_max_pages_truncates_silently():
    data = list(range(257))
    f = _cursor_fetch(data, 10)
    assert list(paginate(f, 10, max_pages=3)) == data[:30]
    assert len(f.calls) == 3                    # 227 items remain: no signal
```

*Self-review pass: "what about the empty source — does it cost one fetch or
zero? a cursor that outlives the page boundary after an insert?"* — more
tests, more minutes, and *every item exactly once* is only as trustworthy as
that afternoon's attention.

**Cost of Part A:** 42 lines above plus a silent-failure surface — this
paginator is one misplaced prefetch away from dropping a page at every
boundary, and nothing in it knows.

## Part B — with the registry

*Same session, same goal.*

**Step 1 — does this guarantee already exist?** Stage-one search on the
registry's search surface:

```console
$ cd /home/danh/src/attest && grep -n pagination index.json
5:      "name": "cursor-pagination",
9:      "summary": "Cursor pagination as a lazy generator. paginate(fetch, page_size, max_pages=None) drives fetch(cursor)->(items, next_cursor). On a stable source: every item yielded exactly once, in order; terminates in <= ceil(n/page_size)+1 fetches.",
```

One hit-set, one package. **Step 2 — read the manifest**
(`packages/cursor-pagination/manifest.json`), verbatim:

- **tier:** `"tier": "property-tested"` — invariants checked over seeded
  random inputs.
- **a contract** (two of four; all `"checked": "harness"`):
  `{"id": "c2", "kind": "ensures", "text": "on a stable source, every item is yielded exactly once, in source order — no duplicates, no gaps", "checked": "harness"}`
  and
  `{"id": "c3", "kind": "ensures", "text": "terminates in <= ceil(n/page_size)+1 fetch calls; empty source costs exactly 1; iteration ends on next_cursor=None or an empty page", "checked": "harness"}`
- **envelope:** `"~24 ms total; ~24 us per page (1000 pages); ~24 ns per item"`
  on workload `"1e6 items, page_size 1000, in-memory list-slice fetch; median of 7 runs, full consumption, output equality verified"`,
  measured on `"archdesk, CPython 3.14.7, x86_64"`, 2026-12-19.
- **scope.not:** `"stable underlying ordering (inserts/deletes between fetches shift cursors — items skipped or duplicated at boundaries); cursor encoding or offset semantics; keyset-SQL details; concurrency; sources that never signal the end"`
- **gotcha**, verbatim:
  `"max_pages truncates silently: the generator just stops, with no 'more remains' signal — track lengths or the next cursor yourself if you need to know"`

That is the entire cost of trust: 36 lines of JSON, no impl read — and Part
A's trap #3 is *already written down* in the registry's gotchas.

**Step 3 — run the gate, don't trust the manifest:**

```console
$ cd /home/danh/src/attest && python3 harness/run.py --only cursor-pagination
OK  cursor-pagination      v0.1.0 gv1  tier=property-tested  reviews=7  fresh=7 stale=0  5/7 red on broken
gate: 1/1 packages green
```

Seven fresh reviews replayed to their recorded results, and `5/7 red on
broken` is *falsification parity*: `impl_broken.py` is Part A's trap #2
incarnate — it prefetches the next page after a full one "to stay ahead,"
then forgets to yield it, skipping a page at every boundary.
`completeness_no_dupes` (review `r1`) and `exact_multiple_pages` (`r2`) are
exactly what catches it. A harness that cannot go red is a harness nobody
trusts.

**Step 4 — use it.** The whole integration:

```python
from impl import paginate                       # packages/cursor-pagination

rows = paginate(fetch, page_size=500)           # fetch(cursor) -> (items, next)
for row in rows:                                # generator: one page per step
    process(row)                                # each item exactly once, in order
```

**Step 5 — leave a review.** The session's probe workload (completeness over
a prime-length source that is not an exact multiple) goes into
`reviews.jsonl` as one JSONL line — *shape, not content*: the item count and
page size are the workload; the shuffle is seeded from params, so any future
session can replay it:

```jsonl
{"id": "r8", "author": "omp:session-2026-12-19-contrast-demo", "pinned": "0.1.0", "workload": {"shape": "seeded shuffled backing list, 257 items (prime), page_size 13 (n % page_size == 10), cursor-driven fetch", "note": "shape-not-content: item count and page size are the shape; RNG seeded from params.seed"}, "check": "completeness_no_dupes", "params": {"seed": 7, "n": 257, "page_size": 13}, "expected": "pass", "note": "usage smoke: completeness on a prime-length non-multiple source; impl_broken diverges to 130 of 257 items"}
```

(Replayed green against `impl.py` before being shown: `completeness_no_dupes`
with `seed=7, n=257, page_size=13` passes; `impl_broken.py` goes red on it —
`130 items out vs 257 in`.)

## Part C — the cost ledger

| | Part A — re-derivation | Part B — registry |
|---|---|---|
| First move | Open a blank file | `grep -n pagination index.json` → one package |
| Lines written | 42 (paginator) + 31 (tests) | 5 (usage) + 1 (review JSONL line) |
| Tests | Hand-rolled; coverage = what the author thought to test | Replayed evidence: 7 reviews — seeded completeness, fetch-count matrices, exact-multiple and empty-source boundaries, invalid-arg battery, one expected-*fail* gotcha record |
| Verification | Self-reviewed; all three traps avoided by *luck* | Gate-green: 7/7 fresh replays + falsification parity (5/7 red on broken) |
| Persistence | Session ends, knowledge goes with it | Gotchas + reviews persist; `r6` keeps failing *by design* to pin the stable-ordering scope |

**Compounding.** The `r8` line from Part B does not just serve this session:
it joins `r1`–`r7` in `reviews.jsonl`, and every future `python3 harness/run.py`
replays it. Each session's usage becomes the next session's pooled test —
evidence accumulates in the registry, not in somebody's scrollback.

Libraries are trust you don't have to rebuild.
