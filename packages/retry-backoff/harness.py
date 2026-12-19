"""attest harness for retry-backoff — runnable reviews, not opinions.

Every check is (impl, params) -> None; pass = return, fail = raise
(spec/review.md). Nothing imports the impl globally: the failure schedule
arrives as params, sleep as a list-recording no-op, rng as a seeded
random.Random. Deterministic under fixed params.
"""
import random

EPS = 1e-9  # float slack for the delay-bound comparison


def _counter_fn(n_fail, value="ok"):
    """fn raising RuntimeError("boom-i") for its first n_fail calls, then
    returning value. Call count is observable via fn.state["calls"]."""
    state = {"calls": 0}

    def fn():
        state["calls"] += 1
        if state["calls"] <= n_fail:
            raise RuntimeError(f"boom-{state['calls']}")
        return value

    fn.state = state
    return fn


def _run(impl, params, n_fail=None, value="ok", jitter=None, seed=None):
    """One instrumented retry: counting fn + delay recorder.

    Returns (exc, result, calls, delays)."""
    if n_fail is None:
        n_fail = params.get("fail_first", 10 ** 9)
    fn = _counter_fn(n_fail, value=value)
    delays = []
    use_rng = random.Random(seed if seed is not None else params.get("seed", 0))
    exc = result = None
    try:
        result = impl.retry(
            fn,
            max_calls=params.get("max_calls", 3),
            base_ms=params.get("base_ms", 100),
            cap_ms=params.get("cap_ms", 10_000),
            jitter=jitter or params.get("jitter", "full"),
            sleep=delays.append,
            rng=use_rng,
        )
    except Exception as e:  # noqa: BLE001 - the exception IS the observation
        exc = e
    return exc, result, fn.state["calls"], delays


def call_bound(impl, params):
    """calls <= max_calls, exactly max_calls when nothing succeeds."""
    mc = params["max_calls"]
    exc, _, calls, _ = _run(impl, params, n_fail=mc + 5)  # every call fails
    if calls != mc:
        raise AssertionError(f"all-fail: calls {calls} != max_calls {mc}")
    if exc is None:
        raise AssertionError("all-fail: expected a re-raised exception")
    exc, res, calls, _ = _run(impl, params, n_fail=0)  # first call succeeds
    if calls != 1 or res != "ok":
        raise AssertionError(f"first-call success: calls {calls}, result {res!r}")


def delay_cap(impl, params):
    """Every recorded delay <= min(cap_ms, base_ms * 2**(k-1)) + EPS."""
    mc, base, cap = params["max_calls"], params["base_ms"], params["cap_ms"]
    _, _, _, delays = _run(impl, params, n_fail=mc)
    if len(delays) != mc - 1:
        raise AssertionError(f"expected {mc - 1} delays, recorded {len(delays)}")
    for k, d in enumerate(delays, start=1):
        bound = min(cap, base * 2 ** (k - 1))
        if d > bound + EPS:
            raise AssertionError(f"delay {d} at k={k} exceeds bound {bound}")


def delay_nonneg(impl, params):
    """No negative sleeps, ever (full jitter draws uniform(0, bound))."""
    mc = params.get("max_calls", 4)
    _, _, _, delays = _run(impl, params, n_fail=mc, jitter="full")
    for k, d in enumerate(delays, start=1):
        if d < 0:
            raise AssertionError(f"negative delay {d} at k={k}")


def success_passthrough(impl, params):
    """fn failing twice then returning a value: retry returns that value,
    calls == 3, and no exception escapes."""
    nfail = params["fail_first"]
    value = params.get("value", "sentinel")
    exc, res, calls, _ = _run(impl, params, n_fail=nfail, value=value)
    if exc is not None:
        raise AssertionError(f"unexpected exception {exc!r}")
    if calls != nfail + 1:
        raise AssertionError(f"calls {calls} != {nfail + 1}")
    if res != value:
        raise AssertionError(f"returned {res!r}, expected {value!r}")


def exception_passthrough(impl, params):
    """fn failing every call: the LAST exception is re-raised and
    calls == max_calls."""
    mc = params["max_calls"]
    exc, _, calls, _ = _run(impl, params, n_fail=mc)
    if exc is None:
        raise AssertionError("no exception raised")
    if str(exc) != f"boom-{mc}":
        raise AssertionError(f"raised {exc!r}, expected last 'boom-{mc}'")
    if calls != mc:
        raise AssertionError(f"calls {calls} != max_calls {mc}")


def fuzz_invariant(impl, params):
    """Tier-3 fuzz: `draws` random (seeded) configurations; call-bound and
    delay-cap invariants must hold for every draw."""
    draws, master = params["draws"], random.Random(params["seed"])
    for i in range(draws):
        mc = master.randint(1, 6)
        base = master.randint(0, 1000)
        cap = master.randint(0, 2000)
        success_on = master.randint(1, mc + 1)  # mc+1 means: never succeeds
        jitter = master.choice(["full", "none"])
        n_fail = success_on - 1 if success_on <= mc else mc
        fn = _counter_fn(n_fail, value=f"v{i}")
        delays = []
        exc = result = None
        try:
            result = impl.retry(
                fn, max_calls=mc, base_ms=base, cap_ms=cap, jitter=jitter,
                sleep=delays.append, rng=random.Random(master.randrange(2 ** 31)),
            )
        except Exception as e:  # noqa: BLE001
            exc = e
        calls = fn.state["calls"]
        # call-bound invariant
        if calls != min(success_on, mc):
            raise AssertionError(f"draw {i}: calls {calls} != min(success_on, max_calls)")
        if calls > mc:
            raise AssertionError(f"draw {i}: calls {calls} > max_calls {mc}")
        if success_on <= mc:
            if result != f"v{i}":
                raise AssertionError(f"draw {i}: result {result!r} != v{i}")
        elif exc is None:
            raise AssertionError(f"draw {i}: all-fail draw returned instead of raising")
        # delay-cap invariant
        for k, d in enumerate(delays, start=1):
            bound = min(cap, base * 2 ** (k - 1))
            if not (0 <= d <= bound + EPS):
                raise AssertionError(
                    f"draw {i}: delay {d} at k={k} outside [0, {bound}] "
                    f"(base={base}, cap={cap}, jitter={jitter}, mc={mc})")


def delay_monotonic_exact(impl, params):
    """GOTCHA check (expected: fail): actual delays are monotone.

    False under full jitter — uniform(0, bound) draws are not sorted.
    Only the BOUND min(cap, base*2^(k-1)) is monotone, never the draws."""
    mc = params["max_calls"]
    _, _, _, delays = _run(impl, params, n_fail=mc, jitter="full", seed=params["seed"])
    for k in range(1, len(delays)):
        if delays[k] < delays[k - 1]:
            raise AssertionError(
                f"delay dropped at k={k + 1}: {delays[k - 1]:.1f} -> {delays[k]:.1f}")


CHECKS = {
    "call_bound": call_bound,
    "delay_cap": delay_cap,
    "delay_nonneg": delay_nonneg,
    "success_passthrough": success_passthrough,
    "exception_passthrough": exception_passthrough,
    "fuzz_invariant": fuzz_invariant,
    "delay_monotonic_exact": delay_monotonic_exact,
}
