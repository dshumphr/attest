"""Token-bucket rate limiter with lazy refill. Stdlib only, single-threaded.

Semantics:
  - The bucket starts full (`burst` tokens) and never holds more.
  - allow(cost=1.0): lazily refill from the injected clock
    (elapsed * rate_per_s, clamped to burst), then consume `cost` iff
    tokens >= cost. Returns True iff cost <= burst AND tokens >= cost.
  - Refill happens on read/allow — no background thread, no timers.
  - rate_per_s == 0 disables refill: only the pre-filled burst is allowed.
  - clock must be monotonic (default time.monotonic, readings in seconds).
    Backward jumps are ignored (elapsed clamped to 0); wall-clock jumps
    would otherwise skew the refill.

Invariants:
  - tokens stay in [0, burst] at all times (refill clamps to burst).
  - allow() never returns True when cost > burst.

Stats live on plain attributes: last_refill (clock time of the last
non-trivial refill), total_allowed, total_refused.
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
        self.last_refill = float(clock())
        self.total_allowed = 0
        self.total_refused = 0

    def _refill(self) -> None:
        now = float(self._clock())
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
