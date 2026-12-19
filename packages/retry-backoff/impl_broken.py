"""Plausible-but-wrong variant: uncapped exponential backoff.

Identical to impl.py except the delay bound drops the min(cap_ms, ...):
delay_k = base_ms * 2**(k-1) with no cap. Plausible because for small
base_ms the cap never binds, so unit tests with default params pass —
it only goes red once base*2^(k-1) exceeds cap_ms (see the delay_cap
review, which uses large base/cap values deliberately).
"""
import random
import time


def retry(fn, max_calls=3, base_ms=100, cap_ms=10_000, jitter="full",
          sleep=time.sleep, rng=None):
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
            bound = base_ms * 2 ** (k - 1)  # BROKEN: no min(cap_ms, ...)
            sleep(rng.uniform(0, bound) if jitter == "full" else bound)
    raise last_exc
