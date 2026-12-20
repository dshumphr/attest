# rate-limiter

Token-bucket rate limiter with lazy refill. Single-threaded, in-process,
stdlib only. Tier: `property-tested` — invariants are checked over seeded
random inputs (`harness.py`, replayed by `harness/run.py`).

```python
from impl import RateLimiter

rl = RateLimiter(rate_per_s=10, burst=20)   # 10/s sustained, 20 burst
rl.allow()          # True  — consumes 1 token (bucket starts full)
rl.allow(cost=5.0)  # True  — consumes 5 tokens
rl.allow(cost=25.0) # False — cost > burst can NEVER be allowed
rl.allow()          # False once tokens < cost

# Stats are plain attributes:
rl.total_allowed, rl.total_refused, rl.last_refill, rl.tokens
```

Refill is **lazy**: every `allow()` (and every `tokens` read) first adds
`elapsed * rate_per_s` tokens, clamped to `burst`. No background thread.
`clock` is injectable (defaults to `time.monotonic`), so refill is
testable without sleeping — see `refill_correctness` in `harness.py`,
which drives a stepped clock schedule.

## API

| Member | Behavior |
|--------|----------|
| `RateLimiter(rate_per_s, burst, clock=time.monotonic)` | `rate_per_s >= 0`, `burst >= 0` (`ValueError` otherwise). Bucket starts full. |
| `allow(cost=1.0)` | Refill, then `True` iff `cost <= burst` and `tokens >= cost`; on True consumes exactly `cost`. |
| `tokens` | Current count after a lazy refill; always in `[0, burst]`. |
| `last_refill` | Clock time of the last non-trivial refill (stats). |
| `total_allowed` / `total_refused` | Monotonic counters (stats). |

## Guarantees (checked by the harness)

- **Burst semantics:** a full bucket admits exactly `burst` units of cost
  1 immediately, then refuses until refill (`burst_semantics`, `r1`).
- **Exact lazy refill:** after a schedule of clock steps, tokens equal
  `min(burst, prev + rate*dt)` at every step and `min(burst, rate*T)`
  overall — replayed on an injected clock, no sleeping
  (`refill_correctness`, `r2`). The wall-clock variant `impl_broken.py`
  fails this (and 3 other reviews) — that is what makes green meaningful.
- **Cost over burst never allowed:** `allow(cost)` with `cost > burst` is
  always False and consumes nothing (`cost_over_burst_never_true`, `r3`).
- **Zero rate:** `rate_per_s == 0` disables refill forever; only the
  pre-filled burst is allowed, even after 1e6 simulated seconds
  (`zero_rate_edge`, `r4`).
- **Fuzz invariants:** 3 000 seeded random ops (clock steps and costs
  drawn from a seeded RNG) against a shadow bucket: tokens stay in
  `[0, burst]`, impl tracks the shadow exactly, refusal happens exactly
  when tokens < cost, counters stay consistent (`property_fuzz`, `r5`).

## Performance envelope

Measured on archdesk, CPython 3.14.7, x86_64 (2026-12-19), workload
*1e6 warm `allow()` calls, rate 1e4/s, burst 1000, real monotonic
clock* (refused path dominates: ~0.7% allowed):

| Path | p50 (warm) |
|------|------------|
| `allow()` refused | ~0.43 µs |
| `allow()` allowed | ~0.49 µs |

Figures include ~0.05 µs of `perf_counter_ns` overhead.

## Gotchas

1. **Burst is not throughput.** A bucket full after idle admits `burst`
   units at once, but sustained allowance is `rate_per_s` per second.
   Budget long-run traffic by the rate; burst only smooths short spikes.
2. **The clock must be monotonic.** Backward jumps are ignored (elapsed
   clamped to 0), but a forward wall-clock jump credits tokens you never
   earned. Default `time.monotonic` is safe; inject your own to test.
3. **Float drift over long idle.** Tokens accumulate as `rate*dt`
   products; over millions of refills, `tokens >= cost` comparisons can
   flip near equality. Conservation is exact in structure (clamped to
   `burst`, never negative), not bit-exact in value.
4. **Bucket ≠ sliding window.** Review `r6` (`sliding_window_exact`) is
   an expected-fail record: a count-based sliding-window limiter refuses
   an op at t=1.0 that the bucket allows, because the window still
   counts events the bucket has already "forgotten". It must keep failing.

## Out of scope

Distributed limiters, concurrent writers (plain floats are not
thread-safe), per-key sharding, wall-clock or rollback-prone clocks, and
sliding-window semantics.

## Verifying

```console
$ cd /home/danh/src/attest && python3 harness/run.py --only rate-limiter
OK  rate-limiter             v0.1.0 gv1  tier=property-tested  reviews=6
    fresh=6 stale=0  4/6 red on broken
```

Four of the six fresh reviews go red on `impl_broken.py` (wall-clock
refill breaks the burst refill step, exact-refill schedule, the
drain-equality tail, and the fuzz shadow), which is the falsification
parity the gate demands.
