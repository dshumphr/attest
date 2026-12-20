"""Runnable checks for rate-limiter.

Contract (spec/review.md): each check is (impl, params) -> None;
pass = return, fail = raise. No global impl import — everything arrives
via the `impl` module argument (which exposes `RateLimiter`). Deterministic
under fixed params; every RNG is seeded from params.
"""
import random


class SteppedClock:
    """Injected clock whose `.now` the check steps between ops (seconds).

    Reads are idempotent (always return `.now`), so a check's shadow
    bucket sees exactly what the impl sees, however often either reads.
    """

    def __init__(self, t0: float = 0.0):
        self.now = float(t0)

    def __call__(self) -> float:
        return self.now


# --------------------------------------------------------------------------
# burst_semantics — burst units allowed immediately, refusals until refill.
# params: {rate, burst} — rate > 0; chosen binary-exact (burst=4, rate=2).
# --------------------------------------------------------------------------
def burst_semantics(impl, params):
    rate = float(params["rate"])
    burst = float(params["burst"])
    clock = SteppedClock(0.0)
    rl = impl.RateLimiter(rate, burst, clock=clock)
    for i in range(int(burst)):
        if not rl.allow(1.0):
            raise AssertionError(
                f"allow #{i + 1} refused: a full bucket must allow {burst} units immediately")
    if rl.allow(1.0):
        raise AssertionError(f"allow #{int(burst) + 1} succeeded: bucket should be empty")
    clock.now = 1.0 / rate  # exactly one refill quantum of wall time
    if not rl.allow(1.0):
        raise AssertionError(f"after {1.0 / rate}s, exactly one unit should be allowed")
    if rl.allow(1.0):
        raise AssertionError("second unit after a single refill quantum should be refused")


# --------------------------------------------------------------------------
# refill_correctness — FakeClock step schedule from params; after each step
# tokens == min(burst, prev + rate*dt), and the total equals
# min(burst, rate * T). The bucket is drained at t0 so the refill is the
# only thing left to measure. Params are binary-exact floats, so the
# comparison is ==, not approx.
# params: {rate, burst, schedule: [t0, t1, ...]} absolute seconds
# --------------------------------------------------------------------------
def refill_correctness(impl, params):
    rate = float(params["rate"])
    burst = float(params["burst"])
    sched = [float(t) for t in params["schedule"]]
    clock = SteppedClock(sched[0])
    rl = impl.RateLimiter(rate, burst, clock=clock)
    if not rl.allow(burst):  # drain: cost == burst is allowed
        raise AssertionError("drain: allow(burst) must succeed on a full bucket")
    expected = 0.0
    prev = sched[0]
    for t in sched[1:]:
        clock.now = t
        expected = min(burst, expected + (t - prev) * rate)  # same op order as impl
        prev = t
        if rl.tokens != expected:
            raise AssertionError(
                f"t={t}: tokens={rl.tokens!r} != expected {expected!r} "
                f"(min(burst, prev + rate*dt))")
        if rl.last_refill != t:
            raise AssertionError(
                f"stats: last_refill={rl.last_refill!r}, expected {t!r}")
    total = sched[-1] - sched[0]
    if rl.tokens != min(burst, rate * total):
        raise AssertionError(
            f"after T={total}s: tokens={rl.tokens!r}, expected "
            f"min(burst, rate*T)={min(burst, rate * total)!r}")


# --------------------------------------------------------------------------
# cost_over_burst_never_true — allow() never True when cost > burst, and a
# refused over-burst call consumes nothing. params: {rate, burst,
# over_costs: [> burst], under_costs: [<= burst, summing to exactly burst]}
# --------------------------------------------------------------------------
def cost_over_burst_never_true(impl, params):
    rate = float(params["rate"])
    burst = float(params["burst"])
    clock = SteppedClock(0.0)
    rl = impl.RateLimiter(rate, burst, clock=clock)
    for c in params["over_costs"]:
        c = float(c)
        if rl.allow(c):
            raise AssertionError(f"allow({c}) returned True with cost > burst {burst}")
        if rl.tokens != burst:
            raise AssertionError(f"refused allow({c}) must not consume tokens")
    for c in params["under_costs"]:
        c = float(c)
        if not rl.allow(c):
            raise AssertionError(f"allow({c}) refused on a full bucket (cost <= burst)")
    drained = burst - sum(float(c) for c in params["under_costs"])
    if rl.tokens != drained:
        raise AssertionError(
            f"after under-burst allows tokens={rl.tokens!r}, expected {drained!r}")


# --------------------------------------------------------------------------
# zero_rate_edge — rate 0 disables refill: only the pre-filled burst,
# however long the clock runs. params: {burst, units}
# --------------------------------------------------------------------------
def zero_rate_edge(impl, params):
    burst = float(params["burst"])
    units = int(params["units"])
    clock = SteppedClock(0.0)
    rl = impl.RateLimiter(0.0, burst, clock=clock)
    for i in range(units):
        if not rl.allow(1.0):
            raise AssertionError(
                f"allow #{i + 1} refused: the pre-filled burst must allow {units}")
    clock.now = 1.0e6  # a million seconds later
    if rl.allow(1.0):
        raise AssertionError("rate=0 refilled over 1e6 s — only the burst is allowed")


# --------------------------------------------------------------------------
# property_fuzz — seeded random allow/refuse sequences against a shadow
# bucket that mirrors the impl's arithmetic op-for-op. Per step: tokens in
# [0, burst], impl == shadow (exact), refuse exactly when tokens < cost
# (and cost > burst never allowed), stats counters consistent.
# params: {seed, n_ops, rate, burst}
# --------------------------------------------------------------------------
def property_fuzz(impl, params):
    rng = random.Random(int(params["seed"]))
    rate = float(params["rate"])
    burst = float(params["burst"])
    n_ops = int(params["n_ops"])
    clock = SteppedClock(0.0)
    rl = impl.RateLimiter(rate, burst, clock=clock)
    shadow = burst          # mirrors the impl's token count
    shadow_last = 0.0       # mirrors last_refill
    for step in range(n_ops):
        if rng.random() < 0.5:  # advance the clock half the time
            clock.now += rng.choice((0.0, 0.05, 0.1, 0.25, 0.5, 1.0))
        cost = rng.choice((0.25, 0.5, 1.0, 2.0, burst + 0.5))
        dt = clock.now - shadow_last
        if dt > 0:
            shadow = min(burst, shadow + dt * rate)
            shadow_last = clock.now
        want = (cost <= burst) and (shadow >= cost)
        got = rl.allow(cost)
        if got != want:
            raise AssertionError(
                f"step {step}: allow({cost}) -> {got}, shadow says {want} "
                f"(tokens={shadow!r}, clock={clock.now!r})")
        if got:
            shadow -= cost
        if not (0.0 <= rl.tokens <= burst):
            raise AssertionError(f"step {step}: tokens {rl.tokens!r} outside [0, {burst}]")
        if rl.tokens != shadow:
            raise AssertionError(
                f"step {step}: impl tokens {rl.tokens!r} != shadow {shadow!r}")
        if rl.total_allowed + rl.total_refused != step + 1:
            raise AssertionError(f"step {step}: stats counters drifted")


# --------------------------------------------------------------------------
# sliding_window_exact — GOTCHA check, expected to FAIL. Asserts the bucket
# behaves exactly like a count-based sliding-window limiter (capacity
# `burst` per window burst/rate seconds). It does not: after a full burst
# plus one refill quantum the bucket admits a fresh unit while the window
# still counts the old events. reviews.jsonl keeps this as expected:"fail".
# params: {rate, burst, ops: [[t, cost], ...]} (all costs 1.0)
# --------------------------------------------------------------------------
def sliding_window_exact(impl, params):
    rate = float(params["rate"])
    burst = int(params["burst"])
    window_s = burst / rate
    clock = SteppedClock(0.0)
    rl = impl.RateLimiter(rate, float(burst), clock=clock)
    events = []  # timestamps of ALLOWED events inside the window
    for i, (t, cost) in enumerate(params["ops"]):
        t = float(t)
        clock.now = t
        got = rl.allow(float(cost))
        while events and t - events[0] >= window_s:
            events.pop(0)
        want = len(events) < burst
        if want:
            events.append(t)
        if got != want:
            raise AssertionError(
                f"op {i} at t={t}: bucket says {got}, sliding-window says "
                f"{want} ({len(events)} events in a {window_s}s window) — "
                "the bucket refills linearly and is NOT a sliding-window limiter")


CHECKS = {
    "burst_semantics": burst_semantics,
    "refill_correctness": refill_correctness,
    "cost_over_burst_never_true": cost_over_burst_never_true,
    "zero_rate_edge": zero_rate_edge,
    "property_fuzz": property_fuzz,
    "sliding_window_exact": sliding_window_exact,
}
