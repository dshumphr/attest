"""retry-backoff: exponential backoff with full/none jitter, injection-friendly.

    from impl import retry
    value = retry(lambda: flaky_call(), max_calls=5)

Delays are in milliseconds; `sleep` receives them as given (real callers
typically pass sleep=lambda ms: time.sleep(ms / 1000)). `rng` and `sleep`
are injected for testability — production callers pass neither.
"""
import random
import time


def retry(fn, max_calls=3, base_ms=100, cap_ms=10_000, jitter="full",
          sleep=time.sleep, rng=None):
    """Call fn() until it succeeds; retry with capped exponential backoff.

    First success wins and its value is returned. If all max_calls attempts
    fail, the last exception is re-raised. The delay before call k+1 is
    bounded by min(cap_ms, base_ms * 2**(k-1)):
      - jitter="full": sleep(rng.uniform(0, bound))
      - jitter="none": sleep(bound)
    """
    if jitter not in ("full", "none"):
        raise ValueError(f"jitter must be 'full' or 'none', got {jitter!r}")
    if rng is None:
        rng = random.Random()
    last_exc = None
    for k in range(1, max_calls + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - retrying anything is the point
            last_exc = exc
            if k == max_calls:
                break
            bound = min(cap_ms, base_ms * 2 ** (k - 1))
            sleep(rng.uniform(0, bound) if jitter == "full" else bound)
    raise last_exc
