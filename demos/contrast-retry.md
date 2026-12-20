# Contrast demo: re-derivation vs registry — `retry-backoff`

Two transcripts of the same task — *"wrap a flaky call in retry with
exponential backoff and jitter, stdlib only"* — in the same registry. One
session rebuilds it from scratch; the other consults. Same loop, different
ledger.

## Part A — without the registry

*Session: "Retry with backoff. It's a for-loop and some doubling — 20 lines."*

It is never 20 lines. Here is what the session writes:

```python
"""Flaky-call retry: capped exponential backoff with full/none jitter.

Sleeps `bound` ms (or a uniform draw in 0..bound under full jitter) between
attempts; first success wins; the last exception is re-raised if all fail.
"""
import random
import time


def retry(fn, max_calls=3, base_ms=100, cap_ms=10_000,
          jitter="full", sleep=time.sleep, rng=None):
    if rng is None:
        rng = random.Random()
    last_exc = None
    for k in range(1, max_calls + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            # TRAP #2 (call count): the sleep belongs BEFORE attempts
            # 2..max_calls only. Hoist it above `return fn()` or drop the
            # break and you sleep once more than you retry — every
            # call-count test goes off by one.
            if k == max_calls:
                break
            bound = base_ms * 2 ** (k - 1)      # TRAP #1 (the cap):
            # where does cap_ms enter? Uncapped doubling is the default
            # failure: base 1000 ms, max_calls=10 -> ~8.5 minutes slept.
            if bound > cap_ms:
                bound = cap_ms
            delay = rng.uniform(0, bound) if jitter == "full" else bound
            # TRAP #3 (monotonicity): under full jitter the DELAYS are
            # not monotone — uniform(0, bound) draws are unsorted (seed 2
            # draws 189.6 then 22.6). Only the BOUND is monotone.
            sleep(delay)
    raise last_exc
```

All three traps are annotated here — but annotations don't run. The classic
failure is shipping the unannotated version: the cap lines deleted (silently
uncapped backoff), the `break` misplaced, or a "sanity" test asserting delays
grow each round. All compile; all pass tests that don't think to look.

So the session writes the tests that would catch them, from memory:

```python
class Recorder:
    """Counting fn + delay list: deterministic, sleeps are recorded."""
    def __init__(self, fail_n):
        self.fail_n = fail_n
        self.calls = 0
        self.delays = []

    def fn(self):
        self.calls += 1
        if self.calls <= self.fail_n:
            raise ConnectionError(f"boom-{self.calls}")
        return "ok"


def test_cap_binds_and_call_count():
    r = Recorder(fail_n=4)
    retry(r.fn, max_calls=5, base_ms=1000, cap_ms=1500,
          jitter="none", sleep=r.delays.append)
    assert r.delays == [1000, 1500, 1500, 1500]   # cap binds from k=2
    assert r.calls == 5                            # exactly max_calls


def test_last_exception_re_raised():
    r = Recorder(fail_n=9)
    try:
        retry(r.fn, max_calls=3, base_ms=10, cap_ms=100,
              jitter="none", sleep=lambda ms: None)
    except ConnectionError as e:
        assert str(e) == "boom-3"                  # LAST, not first
    else:
        raise AssertionError("should have raised")


def test_full_jitter_bounded_not_monotone():
    r = Recorder(fail_n=4)
    retry(r.fn, max_calls=5, base_ms=100, cap_ms=10_000,
          jitter="full", sleep=r.delays.append, rng=random.Random(2))
    assert all(0 <= d <= min(10_000, 100 * 2 ** k)
               for k, d in enumerate(r.delays, 1))
    assert r.delays != sorted(r.delays)   # TRAP #3, pinned: unsorted is
    # the jitter, not a bug. Do not "fix" it — assert the BOUND instead.
```

*Self-review pass: "what if `max_calls=1`? does the loop sleep before the
first call?" — more branches, more minutes, and `every delay <= cap_ms` is
only as trustworthy as that afternoon's attention.*

**Cost of Part A:** 36 lines of code + 41 of tests, and a silent-failure
surface — two deleted lines from sleeping ten minutes, and nothing knows.

## Part B — with the registry

*Same session, same goal.*

**Step 1 — does this guarantee already exist?** Stage-one search on the
registry's search surface:

```console
$ cd /home/danh/src/attest && grep -n retry index.json
41:      "name": "retry-backoff",
45:      "summary": "Exponential-backoff retry with full/none jitter. First success wins; last exception re-raised after max_calls. Delay before call k+1 <= min(cap_ms, base_ms*2^(k-1)); sleep/rng injectable for testability.",
47:      "envelope": "retry() overhead p50 (sleep = no-op recorder)",
```

One hit-set, one package. **Step 2 — read the manifest**
(`packages/retry-backoff/manifest.json`), verbatim:

- **tier:** `"tier": "fuzzed"` — the step above property-tested: seeded
  fuzz draws on top of example-based and boundary reviews.
- **proof-cited contracts** (two of four; all with a cited artifact):
  `{"id": "r1", "kind": "requires", "text": "max_calls >= 1 and base_ms >= 0", "checked": "proof", "proof": "contract.antt"}` and
  `{"id": "r2", "kind": "ensures", "text": "calls_used <= max_calls and every delay_k <= cap_ms", "checked": "proof", "proof": "contract.antt"}`.
  Honest footnote inside `contract.antt`: cite-only (*"no checker re-verifies
  this file yet"*); the stronger exponential bound is harness-claimed only.
- **the fuzz evidence** (review `r6-fuzz`, verbatim note): `"note": "tier-3
  draw count recorded here: draws=200, seed=20261219"` — 200 seeded draws of
  random max_calls/base_ms/cap_ms/jitter/failure patterns; both invariants
  hold on every draw.
- **envelope:** `"~7.1 us per exhausted retry (3 failing calls, exception raised)"`, workload `"1e4 trials, fn always raising, max_calls=3, jitter=full, seeded rng, sleep recording into a list"`, `"archdesk, CPython 3.14.7"`, 2026-12-19 — the retry machinery, not your backoff; wall time is the sleeps.
- **gotchas**, all three verbatim:
  1. `"Full jitter reduces but does not eliminate the thundering herd across independent callers: it decorrelates retries, but two unlucky callers can still draw near-equal delays and collide; only jitter + spreading a base offset truly flattens a herd"`
  2. `"sleep/rng injection exists for testability — real callers pass neither (then rng defaults to random.Random() and delays are unseeded); with injection, pass sleep=lambda ms: time.sleep(ms / 1000) since delays are milliseconds"`
  3. `"delay_monotonic_exact fails under full jitter by design: uniform(0, bound) draws are unsorted; if you need monotone sleeps, use jitter='none'"`

That is the entire cost of trust: 36 lines of JSON, no impl read — and
Part A's trap #3 arrives pre-annotated as gotcha 3, with review `r7` proving it.

**Step 3 — run the gate, don't trust the manifest:**

```console
$ cd /home/danh/src/attest && python3 harness/run.py --only retry-backoff
OK  retry-backoff          v0.1.0 gv1  tier=fuzzed           reviews=7  fresh=7 stale=0  3/7 red on broken
gate: 1/1 packages green
```

Seven fresh reviews replayed to their recorded results, and `3/7 red on
broken` is *falsification parity*: `impl_broken.py` is exactly Part A's
trap #1 — the same loop with the cap lines deleted — and the check that
catches it is `delay_cap` (review `r2-delay-cap`, `base_ms: 1000, cap_ms:
1500, jitter: "none"` on purpose): the broken variant records
1000/2000/4000/8000 where the bound says ≤1500. The third red,
`r7-gotcha-monotonic`, fails on *both* variants by design — the gotcha is
real in the shipped code too. A harness that cannot go red is nobody's.

**Step 4 — use it.** The whole integration:

```python
import time
from impl import retry                            # packages/retry-backoff

data = retry(lambda: fetch(url), max_calls=5, base_ms=250, cap_ms=4_000,
             sleep=lambda ms: time.sleep(ms / 1000))   # delays are ms
```

**Step 5 — leave a review.** The session's probe (fail once, then succeed;
`sleep` injected as a recorder) goes into `reviews.jsonl` as one JSONL line —
*shape, not content*: the sequence is the workload, so any session can replay it:

```jsonl
{"id": "r8-usage-smoke", "author": "omp:session-2026-12-19-contrast-demo", "pinned": "0.1.0", "workload": {"shape": "fail-once-then-succeed probe, sleep as recorder", "note": "deterministic; mirrors the session's own integration smoke test"}, "check": "success_passthrough", "params": {"fail_first": 1, "value": "registry-demo-42"}, "expected": "pass", "note": "usage smoke: one flaky call then success returns that value with calls == 2"}
```

(Replayed green against `impl.py` before being shown: the value returns after exactly 2 calls.)

## Part C — the cost ledger

| | Part A — re-derivation | Part B — registry |
|---|---|---|
| First move | Open a blank file | `grep -n retry index.json` → one package |
| Lines written | 36 (retry) + 41 (tests) | 5 (integration) + 1 (review JSONL line) |
| Tests | Hand-rolled; coverage = what the author thought to test | Replayed evidence: 7 reviews — call-bound, cap-binding delays, nonneg jitter draws, both passthroughs, 200-draw fuzz, monotonicity gotcha (+1 from Step 5) |
| Verification | Self-reviewed; all three traps avoided by *attention* | Gate-green: 7/7 fresh replays + falsification parity (3/7 red on broken, cap checks doing the work) |
| Persistence | Session ends, knowledge goes with it | Gotchas + reviews persist; `r7` keeps failing *by design* to document the jitter, and Part A's trap #1 survives in `impl_broken.py` forever |

**Compounding.** The `r8` line joins `r1`–`r7` in `reviews.jsonl`, and every
future `python3 harness/run.py` replays it. The next session that writes
uncapped backoff from memory rediscovers trap #1 the expensive way — unless
`grep retry index.json` answers first. Evidence compounds in the registry.

Backoff is the easy part. The trust — that the cap binds, that the call
count is exact, that the herd thins — is what you don't have to rebuild.