"""Plausible-but-wrong variant: FIFO eviction.

Identical to impl.py except that reads do NOT mark keys as recently used —
eviction therefore removes the oldest-INSERTED entry instead of the
least-RECENTLY-USED one. Everything else (lazy TTL expiry, capacity bound,
per-put eviction) is the same. Falsification target: eviction_order must go
red here while passing on the real impl.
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
        # key -> (value, expiry_s | None); ordered oldest-INSERTED first.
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
            del self._data[key]
            return None
        # BROKEN (FIFO): no move_to_end — reads do not refresh recency.
        return self._data[key][0]

    def put(self, key, value):
        expiry = self._expiry()
        if key in self._data:
            self._data[key] = (value, expiry)
            return
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)  # evicts oldest-INSERTED (FIFO)
        self._data[key] = (value, expiry)

    def __len__(self):
        return len(self._data)

    def __contains__(self, key):
        if key in self._data and self._expired(key):
            del self._data[key]
            return False
        return key in self._data
