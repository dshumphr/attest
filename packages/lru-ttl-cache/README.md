# lru-ttl-cache

Bounded LRU cache with lazy TTL expiry. Single-threaded, in-process,
stdlib only. Tier: `property-tested` — invariants are checked over seeded
random inputs (`harness.py`, replayed by `harness/run.py`).

```python
from impl import LRUCache

cache = LRUCache(capacity=128)          # len(cache) <= 128, always
cache.put("session:42", {"user": "ana"})
cache.get("session:42")                 # -> {'user': 'ana'}  (marks recently used)
cache.get("session:43")                 # -> None             (miss)

# TTL: entries expire ttl_ms after write
cache = LRUCache(capacity=1000, ttl_ms=5_000)
cache.put("otp", "482913")
cache.get("otp")                        # hits for 5 s, then None
```

`clock` is injectable (defaults to `time.monotonic`), which makes expiry
testable without sleeping — see `ttl_expiry_with_injected_clock` in
`harness.py` for the FakeClock pattern the reviews use.

## API

| Member | Behavior |
|--------|----------|
| `LRUCache(capacity, ttl_ms=0, clock=time.monotonic)` | `capacity >= 1`, `ttl_ms >= 0` (`ValueError` otherwise). `ttl_ms=0` disables expiry; the clock is never consulted. |
| `get(key)` | Value or `None`. A live hit marks the key most-recently-used. An expired entry is deleted on read and reported as a miss. |
| `put(key, value)` | Insert or update. When a **new** key overflows capacity, the least-recently-used entry is evicted — eviction happens per-put. |
| `len(cache)` | Stored entries, **including expired-but-untouched ones**. |
| `key in cache` | Membership; lazily expires the key first. |

## Guarantees (checked by the harness)

- **Capacity bound:** `len(cache) <= capacity` at every step — verified over
  4 000 seeded random ops (`capacity_bound_property`, review `r1`).
- **LRU eviction:** a recently-read entry survives the next overflow; the
  least-recently-used one is evicted (`eviction_order`, `r2`). The FIFO
  variant `impl_broken.py` fails exactly this check — the harness goes red.
- **Lazy TTL:** expired key → `get` returns `None`, the entry is deleted, and
  `len` drops (`ttl_expiry_with_injected_clock`, `r3`), on an injected clock
  schedule, no sleeping involved.
- **Miss semantics:** empty-cache and never-put keys return `None`
  (`get_miss_none`, `r4`); length bookkeeping and membership stay consistent
  under overflow (`len_contains`, `r5`).

## Performance envelope

Measured on archdesk, CPython 3.14.7, x86_64 (2026-12-19), workload
*1e4 keys, 90/10 hit/miss, capacity 128*:

| Op | p50 (warm) |
|----|------------|
| `get` (hit or miss) | ~0.28 µs |
| `put` (new key, per-put eviction path) | ~0.58 µs |

Figures include ~0.05 µs of `perf_counter_ns` overhead.

## Gotchas

1. **Lazy TTL occupies slots.** An expired entry stays unreadable but keeps
   its slot until it is touched (`get`/`in`) or evicted by a later `put`.
   `len()` does *not* drop on expiry alone — review `r6`
   (`expired_frees_slot_immediately`) is an expected-fail record asserting
   the naive behavior; it documents this and must keep failing.
2. **The clock must be monotonic.** With the default `time.monotonic` this is
   free; inject a wall clock and NTP steps / suspend-resume will skew expiry
   (a backward jump extends apparent life, a forward jump expires early).
3. **Eviction is per-put, not a sweep.** Nothing runs in the background:
   the LRU victim is chosen when a new key arrives and the cache is full.
   Expectations like "expired entries are cleaned up periodically" are wrong.

## Out of scope

Distributed caches, persistence, concurrent writers (the dict/OrderedDict
is not thread-safe), and rollback-prone clocks.

## Verifying

```console
$ cd /tmp/attest && python3 harness/run.py --only lru-ttl-cache
OK  lru-ttl-cache            v0.1.0 gv1  tier=property-tested  reviews=6
    fresh=6 stale=0  2/6 red on broken
```

Two of the six fresh reviews go red on `impl_broken.py` (FIFO eviction
fails the LRU order check; the lazy-TTL gotcha check fails by design),
which is the falsification parity the gate demands.
