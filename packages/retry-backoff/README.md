# retry-backoff

Exponential-backoff retry for anything that flakes: call `fn` until it
succeeds, sleeping a capped, optionally jittered backoff between attempts.
Attest tier **fuzzed** — seeded fuzz reviews plus example-based and
boundary reviews, all replayed by the gate.

```
python3 harness/run.py --only retry-backoff   # from the attest root
```

## Usage

```python
import time
from impl import retry

# Basic: up to 5 attempts, 250 ms first backoff, capped at 4 s.
# Delays are MILLISECONDS — convert for the real clock:
data = retry(
    lambda: fetch(url),
    max_calls=5, base_ms=250, cap_ms=4_000,
    sleep=lambda ms: time.sleep(ms / 1000),
)
```

First success wins and its value is returned. If all `max_calls` attempts
fail, the **last** exception is re-raised (no exception wrapping, no
sentinel returns).

Jitter modes:

```python
retry(fn, jitter="full")  # sleep(rng.uniform(0, bound))  — decorrelates callers
retry(fn, jitter="none")  # sleep(bound)                  — deterministic delays
```

where `bound = min(cap_ms, base_ms * 2**(k-1))` for the delay before call
`k+1`. `rng` defaults to `random.Random()` when not passed.

Testability injection — the harness itself uses this: pass a list as
`sleep` to record delays, and a seeded `random.Random` as `rng`:

```python
delays = []
value = retry(flaky, max_calls=4, sleep=delays.append, rng=random.Random(0))
assert all(d <= min(cap, base * 2 ** k) for k, d in enumerate(delays))
```

Real callers pass neither `sleep` nor `rng` (see gotcha 2).

## Guarantees

Contract `r1` (requires) and `r2` (ensures), cite-only AnTT-style
artifact [`contract.antt`](contract.antt), `checked: "proof"` (D6: the
registry points at the proof artifact; no checker re-verifies it yet):

- **r1**: `max_calls >= 1 and base_ms >= 0`
- **r2**: `calls_used <= max_calls and every delay_k <= cap_ms`

Harness-checked claims, separate `checked: "harness"` manifest entries,
mechanically replayed on every gate run:

- **h1** `calls_used <= max_calls` — checks `call_bound`,
  `exception_passthrough`, and every `fuzz_invariant` draw.
- **h2** `every delay <= min(cap_ms, base_ms * 2**(k-1))` — checks
  `delay_cap`, `delay_nonneg`, and every fuzz draw.

Evidence (reviews.jsonl, all pinned to 0.1.0):

| Review | Establishes |
|---|---|
| `r1-call-bound` | exactly `max_calls` calls when all fail; 1 when the first succeeds |
| `r2-delay-cap` | recorded delays hit the bound exactly (jitter=none, cap-binding base/cap) |
| `r3-delay-nonneg` | full-jitter draws never go negative (seeded) |
| `r4-success-passthrough` | succeed-on-3rd-call returns that value, `calls == 3` |
| `r5-exception-passthrough` | all-fail re-raises the *last* exception, `calls == max_calls` |
| `r6-fuzz` | **200 seeded draws** of random max_calls/base_ms/cap_ms/jitter/failure patterns; both invariants hold on every draw (tier-3 draw count recorded in the review note) |
| `r7-gotcha-monotonic` | expected **fail**: actual delays are not monotone under full jitter |

Falsification parity: [`impl_broken.py`](impl_broken.py) drops the
`min(cap_ms, ...)` cap. It passes `r2`'s shape until base*2^(k-1) exceeds
the cap — which `r2-delay-cap` arranges deliberately (base 1000, cap
1500): the broken variant records 1000/2000/4000/8000 and goes red.

## Envelope

Retry overhead with `sleep` injected as a no-op recorder: **~7.1 µs p50**
per exhausted retry (3 failing calls, exception raised), 1e4 trials,
archdesk / CPython 3.14.7, 2026-12-19. This measures the retry machinery,
not your backoff — real wall time is dominated by the sleeps.

## Gotchas

1. **Full jitter reduces but does not eliminate the thundering herd.**
   Across *independent* callers it decorrelates retries, but two unlucky
   callers can still draw near-equal delays and collide. For a true herd
   flattening, add a per-caller spread (e.g. jitter around a staggered
   start offset) — this package only owns the per-call delay.
2. **`sleep`/`rng` injection exists for testability; real callers pass
   neither.** Default `rng` is a fresh `random.Random()` (unseeded — delays
   vary run to run, which is the point of full jitter), and `sleep` is
   `time.sleep` receiving **milliseconds**, so production code normally
   wraps it: `sleep=lambda ms: time.sleep(ms / 1000)`.
3. **Delays are not monotone under full jitter** — only their bound is.
   That is review `r7-gotcha-monotonic`, an expected-fail record: seed 2
   draws 189.6 ms then 22.6 ms. If you need monotone sleeps, use
   `jitter="none"`; the bound `min(cap_ms, base_ms*2^(k-1))` is monotone
   in both modes.
