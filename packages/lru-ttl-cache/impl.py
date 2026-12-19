"""Bounded LRU cache with lazy TTL expiry. Stdlib only, single-threaded.

Semantics:
  - get(key): return the value or None. Expiry is LAZY: an expired entry is
    dropped on read and reported as a miss. Until it is touched (or evicted)
    it keeps occupying its slot.
  - put(key, value): insert or update. When a NEW key overflows capacity the
    least-recently-used entry is evicted — eviction happens per-put, not as a
    background sweep.
  - ttl_ms == 0 disables expiry entirely (clock is never consulted).
  - clock must be monotonic (default time.monotonic; readings in seconds).
    Wall-clock jumps would skew expiry.

Invariant: len(cache) <= capacity at all times.
"""
import time
from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity: int, ttl_ms: float = 0, clock=time.monotonic):
        if capacity < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity}")
        if ttl_ms < 0:
            raise ValueError(f"ttl_ms must be >= 0, got {ttl_ms}")
        self.capacity = capacity
        self._ttl_s = ttl_ms / 1000.0
        self._clock = clock
        # key -> (value, expiry_s | None); ordered oldest (LRU) first.
        self._data: "OrderedDict" = OrderedDict()

    def _expiry(self):
        return self._clock() + self._ttl_s if self._ttl_s > 0 else None

    def _expired(self, key) -> bool:
        expiry = self._data[key][1]
        return expiry is not None and self._clock() >= expiry

    def get(self, key):
        if key not in self._data:
            return None
        if self._expired(key):
            del self._data[key]  # lazy expiry: expired -> miss + delete
            return None
        self._data.move_to_end(key)
        return self._data[key][0]

    def put(self, key, value):
        expiry = self._expiry()
        if key in self._data:
            self._data[key] = (value, expiry)
            self._data.move_to_end(key)
            return
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)  # evict least-recently-used
        self._data[key] = (value, expiry)

    def __len__(self):
        return len(self._data)

    def __contains__(self, key):
        if key in self._data and self._expired(key):
            del self._data[key]
            return False
        return key in self._data
