# Contrast demo: re-derivation vs registry — `lru-ttl-cache`

Two transcripts of the same task — *"I need a bounded cache with lazy TTL
expiry, stdlib only"* — in the same registry. One session rebuilds it from
scratch; the other consults. Same problem, different ledger.

## Part A — without the registry

*Session: "LRU cache with TTL. I'll just write it — it's like 40 lines."*

It is never 40 lines. Here is what the session writes:

```python
"""Bounded LRU cache with lazy TTL expiry. Single-threaded, stdlib only.

Invariant: len(cache) <= capacity at all times. Expired entries are dropped
on read (lazy). ttl_ms == 0 disables expiry; the clock is never consulted.
"""
import time
from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity, ttl_ms=0, clock=time.monotonic):
        if capacity < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity}")
        if ttl_ms < 0:
            raise ValueError(f"ttl_ms must be >= 0, got {ttl_ms}")
        self.capacity = capacity
        self._ttl_s = ttl_ms / 1000.0
        self._clock = clock
        # key -> (value, expiry_s | None); ordered LRU-first.
        self._data = OrderedDict()

    def _expiry(self):
        return self._clock() + self._ttl_s if self._ttl_s > 0 else None

    def _expired(self, key):
        expiry = self._data[key][1]
        return expiry is not None and self._clock() >= expiry

    def get(self, key):
        if key not in self._data:
            return None
        if self._expired(key):
            # TRAP #2: if the ttl check lived only in put(), this entry
            # reads back stale until the next write. Expiry must be
            # re-checked on every read.
            del self._data[key]          # lazy: expired -> miss + delete
            return None
        # TRAP #1: this one line is the whole "L" in "LRU".
        # Drop it and the cache silently becomes FIFO — and every test
        # that overflows without interleaving reads still passes.
        self._data.move_to_end(key)
        return self._data[key][0]

    def put(self, key, value):
        expiry = self._expiry()
        if key in self._data:            # re-put: update in place
            self._data[key] = (value, expiry)
            self._data.move_to_end(key)
            return
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)   # evict least-recently-used
        self._data[key] = (value, expiry)

    def __len__(self):
        return len(self._data)

    def __contains__(self, key):
        if key in self._data and self._expired(key):
            del self._data[key]
            return False
        return key in self._data
```

Both traps are annotated here — but annotations don't run. The classic
failure is shipping the unannotated version: no `move_to_end` on `get`
(silently FIFO), or TTL checked only on `put` (stale reads). Both compile.
Both pass every test that doesn't think to look.

So the session writes the tests that would catch them, from memory:

```python
class FakeClock:
    """Pops readings from a schedule; makes expiry testable without sleeping."""
    def __init__(self, schedule):
        self._s = [float(x) for x in schedule]
        self._i = 0
    def __call__(self):
        v = self._s[min(self._i, len(self._s) - 1)]
        self._i += 1
        return v


def test_lru_eviction_order():
    c = LRUCache(capacity=2)             # ttl_ms=0: clock never consulted
    c.put("a", 1); c.put("b", 2)
    c.get("a")                           # refresh recency of "a"
    c.put("c", 3)                        # overflow -> evicts "b", not "a"
    assert c.get("b") is None
    assert c.get("a") == 1
    assert len(c) == 2


def test_lazy_ttl_with_fake_clock():
    clock = FakeClock([0.0, 0.01, 0.01, 5.0])  # put, hit, hit, post-ttl read
    c = LRUCache(capacity=2, ttl_ms=50, clock=clock)
    c.put("k", "v")
    assert c.get("k") == "v"
    assert c.get("k") == "v"
    assert c.get("k") is None            # clock past ttl: miss + delete
    assert len(c) == 0
```

*Self-review pass: "what about `__contains__` on an expired key? a re-put
under overflow?" — more tests, more minutes, and `len(cache) <= capacity`
is only as trustworthy as that afternoon's attention.*

**Cost of Part A:** 90 lines above, plus a silent-failure surface — this
cache is one deleted line away from being wrong, and nothing in it knows.

## Part B — with the registry

*Same session, same goal.*

**Step 1 — does this guarantee already exist?** Stage-one search on the
registry's search surface:

```console
$ cd /tmp/attest && grep -n cache index.json
17:      "name": "lru-ttl-cache",
21:      "summary": "Bounded LRU cache with lazy TTL expiry. Single-threaded, in-process, stdlib only. len(cache) <= capacity always holds; expired entries are dropped on read (lazy); put evicts the least-recently-used entry per-put; ttl_ms=0 disables expiry.",
```

One hit-set, one package. **Step 2 — read the manifest**
(`packages/lru-ttl-cache/manifest.json`), verbatim:

- **tier:** `"tier": "property-tested"` — invariants checked over seeded
  random inputs.
- **a contract** (one of four; all `"checked": "harness"`):
  `{"id": "c4", "kind": "ensures", "text": "expired key -> get returns None and the entry is deleted (lazy TTL)", "checked": "harness"}`
- **envelope:** `"~0.28 us get, ~0.58 us put (incl. ~0.05 us timer overhead)"`
  on workload `"1e4 keys, 90/10 hit/miss, capacity 128"`, measured on
  `"archdesk, CPython 3.14.7, x86_64"`, 2026-12-19.
- **scope.not:** `"distributed; persistence; concurrent writers; wall-clock or rollback-prone clocks"`
- **gotchas**, all three verbatim:
  1. `"Lazy TTL: an expired entry stays unreadable but occupies its slot until touched (get/contains) or evicted by a later put — len() does not drop on expiry alone"`
  2. `"The clock must be monotonic: wall-clock jumps (NTP steps, suspend) skew expiry; inject your own clock to test"`
  3. `"Eviction happens per-put, only when a NEW key overflows capacity — there is no background sweep"`

That is the entire cost of trust: 36 lines of JSON, no impl read.

**Step 3 — run the gate, don't trust the manifest:**

```console
$ cd /tmp/attest && python3 harness/run.py --only lru-ttl-cache
OK  lru-ttl-cache          v0.1.0 gv1  tier=property-tested  reviews=6  fresh=6 stale=0  2/6 red on broken
gate: 1/1 packages green
```

Six fresh reviews replayed to their recorded results, and `2/6 red on
broken` is *falsification parity*: `impl_broken.py` is exactly Part A's
trap #1 — the same code minus the `move_to_end` line — and review `r2`'s
`eviction_order` check (`put a, put b, get a, put c` → `b` dies, `a` lives)
is what catches it. A harness that cannot go red is a harness nobody trusts.

**Step 4 — use it.** The whole integration:

```python
from impl import LRUCache              # packages/lru-ttl-cache, or vendored

cache = LRUCache(capacity=128, ttl_ms=5_000)
cache.put("session:42", {"user": "ana"})
assert cache.get("session:42") == {"user": "ana"}    # live hit
assert cache.get("session:43") is None               # miss
```

**Step 5 — leave a review.** The session's probe workload (never-put miss +
live hit on a capacity-128 cache) goes into `reviews.jsonl` as one JSONL
line — *shape, not content*: the probe sequence and capacity are the
workload; no data, so any future session can replay it:

```jsonl
{"id": "r7", "author": "omp:session-2026-12-19-contrast-demo", "pinned": "0.1.0", "workload": {"shape": "empty-cache + never-put + live-hit probes, capacity 128", "note": "deterministic; mirrors the session's own integration smoke test"}, "check": "get_miss_none", "params": {"capacity": 128}, "expected": "pass", "note": "usage smoke: never-put key misses with None; hit returns the stored value"}
```

(Replayed green against `impl.py` before being shown: `get_miss_none` with
`capacity=128` passes.)

## Part C — the cost ledger

| | Part A — re-derivation | Part B — registry |
|---|---|---|
| First move | Open a blank file | `grep -n cache index.json` → one package |
| Lines written | 61 (cache) + 29 (tests) | 6 (integration) + 1 (review JSONL line) |
| Tests | Hand-rolled; coverage = what the author thought to test | Replayed evidence: 6 reviews — seeded property (4 000 ops), scripted sequences, FakeClock schedules |
| Verification | Self-reviewed; both traps avoided by *luck* | Gate-green: 6/6 fresh replays + falsification parity (2/6 red on broken) |
| Persistence | Session ends, knowledge goes with it | Gotchas + reviews persist; `r6` keeps failing *by design* to document lazy TTL |

**Compounding.** The `r7` line from Part B does not just serve this session:
it joins `r1`–`r6` in `reviews.jsonl`, and every future
`python3 harness/run.py` replays it. Each session's usage becomes the next
session's pooled test — evidence accumulates in the registry, not in
somebody's scrollback.

Libraries are trust you don't have to rebuild.