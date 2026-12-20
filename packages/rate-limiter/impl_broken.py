"""Plausible-but-wrong variant: refill reads the WALL clock.

Identical to impl.py except that _refill() takes its timestamp from
time.time() instead of the injected clock — the schedule the caller
drives (and the tests) is ignored. On a frozen or stepped test clock
the bucket therefore never refills (real elapsed time between calls is
microseconds), so refill_correctness and the refill step of
burst_semantics go red here while passing on the real impl.
"""
import time


class RateLimiter:
    def __init__(self, rate_per_s: float, burst: float, clock=time.monotonic):
        if rate_per_s < 0:
            raise ValueError(f"rate_per_s must be >= 0, got {rate_per_s}")
        if burst < 0:
            raise ValueError(f"burst must be >= 0, got {burst}")
        self.rate = float(rate_per_s)
        self.burst = float(burst)
        self._clock = clock
        self._tokens = float(burst)
        # public stats
        self.last_refill = time.time()  # BROKEN: wall clock, not self._clock
        self.total_allowed = 0
        self.total_refused = 0

    def _refill(self) -> None:
        now = time.time()  # BROKEN: ignores the injected clock
        elapsed = now - self.last_refill
        if elapsed > 0:
            self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
            self.last_refill = now

    @property
    def tokens(self) -> float:
        """Current token count after a lazy refill. Never exceeds burst."""
        self._refill()
        return self._tokens

    def allow(self, cost: float = 1.0) -> bool:
        """Refill, then consume `cost` if affordable. True iff cost <= burst
        and tokens >= cost."""
        self._refill()
        if cost > self.burst:
            self.total_refused += 1
            return False
        if self._tokens >= cost:
            self._tokens -= cost
            self.total_allowed += 1
            return True
        self.total_refused += 1
        return False
