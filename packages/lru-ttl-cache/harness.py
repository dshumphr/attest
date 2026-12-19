"""Runnable checks for lru-ttl-cache.

Contract (spec/review.md): each check is (impl, params) -> None;
pass = return, fail = raise. No global impl import — everything arrives
via the `impl` module argument (which exposes `LRUCache`). Deterministic
under fixed params; every RNG is seeded from params.
"""
import random


class FakeClock:
    """Injected clock: pops successive readings from a schedule (seconds).

    Once the schedule is exhausted, the last reading repeats, so an
    'expired' schedule entry keeps everything past expiry expired.
    """

    def __init__(self, schedule):
        if not schedule:
            raise ValueError("schedule must be non-empty")
        self._s = [float(x) for x in schedule]
        self._i = 0

    def __call__(self) -> float:
        v = self._s[min(self._i, len(self._s) - 1)]
        self._i += 1
        return v


# --------------------------------------------------------------------------
# capacity_bound_property — invariant checks over seeded random inputs.
# params: {seed, n_ops, capacity, hit_ratio}
# --------------------------------------------------------------------------
def capacity_bound_property(impl, params):
    rng = random.Random(int(params["seed"]))
    n_ops = int(params["n_ops"])
    cap = int(params["capacity"])
    hit_ratio = float(params["hit_ratio"])
    key_space = 8 * cap + 16

    cache = impl.LRUCache(capacity=cap)
    written = {}   # key -> last value put (for get consistency)
    touched = []   # keys seen so far (hit_ratio picks from these)
    for step in range(n_ops):
        if touched and rng.random() < hit_ratio:
            key = touched[rng.randrange(len(touched))]
        else:
            key = rng.randrange(key_space)
        if rng.random() < 0.7:  # put
            value = step
            touched.append(key)
            cache.put(key, value)
            written[key] = value
            if cache.get(key) != value:
                raise AssertionError(f"step {step}: put/get mismatch for key {key!r}")
            if key not in cache:
                raise AssertionError(f"step {step}: key {key!r} missing right after put")
        else:  # get — consistency against the written shadow
            got = cache.get(key)
            if got is not None and written.get(key) != got:
                raise AssertionError(
                    f"step {step}: key {key!r} returned {got!r}, never written as it")
            if (got is None) == (key in cache):
                raise AssertionError(
                    f"step {step}: get/contains disagree for key {key!r} (got={got!r})")
        if len(cache) > cap:
            raise AssertionError(f"step {step}: len={len(cache)} exceeds capacity {cap}")


# --------------------------------------------------------------------------
# eviction_order — deterministic scripted ops, then final-state assertions.
# params: {capacity, ops: [[kind, key, value?], ...], expect: {key: value|None}, len}
# --------------------------------------------------------------------------
def eviction_order(impl, params):
    cache = impl.LRUCache(capacity=int(params["capacity"]))
    for op in params["ops"]:
        if op[0] == "put":
            cache.put(op[1], op[2])
        elif op[0] == "get":
            cache.get(op[1])
        else:
            raise ValueError(f"unknown op {op!r}")
    for key, want in (params.get("expect") or {}).items():
        got = cache.get(key)
        if got != want:
            raise AssertionError(f"key {key!r}: expected {want!r}, got {got!r}")
    if "len" in params and len(cache) != int(params["len"]):
        raise AssertionError(f"expected len {params['len']}, got {len(cache)}")


# --------------------------------------------------------------------------
# ttl_expiry_with_injected_clock — FakeClock step schedule from params.
# params: {capacity, ttl_ms, hits, schedule: [seconds, ...]}
# One clock reading per put / expiry-checking get-or-contains, in order.
# --------------------------------------------------------------------------
def ttl_expiry_with_injected_clock(impl, params):
    clock = FakeClock(params["schedule"])
    cache = impl.LRUCache(
        capacity=int(params["capacity"]), ttl_ms=float(params["ttl_ms"]), clock=clock)
    cache.put("k", "v")                      # consumes schedule[0]
    for i in range(int(params["hits"])):     # still inside ttl -> hits
        if cache.get("k") != "v":
            raise AssertionError(f"pre-expiry get #{i} missed")
    if "k" not in cache:                     # still inside ttl
        raise AssertionError("contains missed a live key")
    if cache.get("k") is not None:           # clock now past ttl -> miss
        raise AssertionError("expired key still readable")
    if "k" in cache:
        raise AssertionError("expired key still in cache after miss")
    if len(cache) != 0:
        raise AssertionError("expired key not deleted (lazy expiry broken)")


# --------------------------------------------------------------------------
# get_miss_none — plain miss/hit basics. params: {capacity}
# --------------------------------------------------------------------------
def get_miss_none(impl, params):
    cache = impl.LRUCache(capacity=int(params["capacity"]))
    if cache.get("ghost") is not None:
        raise AssertionError("get on empty cache must be None")
    cache.put("a", 1)
    if cache.get("b") is not None:
        raise AssertionError("get on never-put key must be None")
    if cache.get("a") != 1:
        raise AssertionError("hit must return the stored value")


# --------------------------------------------------------------------------
# len_contains — length bookkeeping and membership. params: {capacity, n_keys}
# --------------------------------------------------------------------------
def len_contains(impl, params):
    cap = int(params["capacity"])
    n_keys = int(params["n_keys"])
    cache = impl.LRUCache(capacity=cap)
    if len(cache) != 0:
        raise AssertionError("fresh cache must be empty")
    if "x" in cache:
        raise AssertionError("fresh cache contains 'x'?")
    for i in range(n_keys):
        cache.put(i, i)
        if i not in cache:
            raise AssertionError(f"key {i} missing right after put")
        if len(cache) > cap:
            raise AssertionError(f"len {len(cache)} exceeds capacity {cap}")
    want = min(n_keys, cap)
    if len(cache) != want:
        raise AssertionError(f"expected len {want}, got {len(cache)}")
    if (0 in cache) != (n_keys <= cap):
        raise AssertionError("membership inconsistent with eviction")


# --------------------------------------------------------------------------
# expired_frees_slot_immediately — GOTCHA check, expected to FAIL.
# params: {capacity, ttl_ms, schedule: [seconds, ...]}
# Asserts the naive expectation: len drops the moment the ttl passes, with
# no access. Lazy TTL says no: the expired entry occupies its slot until
# touched or evicted. reviews.jsonl keeps this as expected: "fail".
# --------------------------------------------------------------------------
def expired_frees_slot_immediately(impl, params):
    clock = FakeClock(params["schedule"])
    cache = impl.LRUCache(
        capacity=int(params["capacity"]), ttl_ms=float(params["ttl_ms"]), clock=clock)
    cache.put("a", 1)          # reading 1
    clock()                    # advance past ttl without touching "a"
    if len(cache) != 0:
        raise AssertionError(
            f"len={len(cache)} after expiry: expired entry still occupies its "
            "slot until touched or evicted (lazy TTL)")


CHECKS = {
    "capacity_bound_property": capacity_bound_property,
    "eviction_order": eviction_order,
    "ttl_expiry_with_injected_clock": ttl_expiry_with_injected_clock,
    "get_miss_none": get_miss_none,
    "len_contains": len_contains,
    "expired_frees_slot_immediately": expired_frees_slot_immediately,
}
