"""Runnable checks for cursor-pagination.

Contract (spec/review.md): each check is (impl, params) -> None;
pass = return, fail = raise. No global impl import — everything arrives
via the `impl` module argument (which exposes `paginate`). Deterministic
under fixed params; every RNG is seeded from params.

Canonical fetch used by the checks (the "cursor-driven" contract from
the manifest): a backing list `data`, cursor = `str(start_index)`,
`next_cursor = str(end)` while items remain and `None` once the source is
exhausted. A check may count fetch calls via the `calls` dict.
"""
import math
import random

def _cursor_fetch(data, page_size, calls=None):
    """Build a cursor-driven fetch over `data` (see module docstring)."""
    def fetch(cursor):
        if calls is not None:
            calls["n"] += 1
        start = 0 if cursor is None else int(cursor)
        chunk = list(data[start:start + page_size])
        end = start + len(chunk)
        return chunk, (str(end) if end < len(data) else None)
    return fetch


def _shuffled(n, seed):
    data = list(range(n))
    random.Random(seed).shuffle(data)
    return data


# --------------------------------------------------------------------------
# completeness_no_dupes — every item exactly once, in order; non-multiples
# of page_size included. params: {seed, n, page_size}
# --------------------------------------------------------------------------
def _completeness_no_dupes(impl, params):
    seed = int(params["seed"])
    n = int(params["n"])
    page_size = int(params["page_size"])
    data = _shuffled(n, seed)
    out = list(impl.paginate(_cursor_fetch(data, page_size), page_size))
    if out != data:
        raise AssertionError(
            f"pagination diverged: {len(out)} items out vs {n} in "
            f"(dupes/gaps/order) for n={n}, page_size={page_size}")


# --------------------------------------------------------------------------
# exact_multiple_pages — n % page_size == 0: full pages only, output equal
# to the source, and exactly n / page_size fetch calls (no trailing fetch:
# the cursor is None on the last full page). params: {n, page_size, seed?}
# --------------------------------------------------------------------------
def _exact_multiple_pages(impl, params):
    n = int(params["n"])
    page_size = int(params["page_size"])
    if n % page_size != 0:
        raise AssertionError(f"params: {n} % {page_size} != 0")
    data = _shuffled(n, int(params.get("seed", 0)))
    calls = {"n": 0}
    out = list(impl.paginate(_cursor_fetch(data, page_size, calls), page_size))
    if out != data:
        raise AssertionError(f"exact-multiple boundary lost items: {len(out)} vs {n}")
    want = n // page_size
    if calls["n"] != want:
        raise AssertionError(f"fetch calls {calls['n']} != {want} pages")


# --------------------------------------------------------------------------
# termination_bound — fetch calls <= ceil(n / page_size) + 1 for every
# (n, page_size) pair, and the full source is consumed.
# params: {pairs: [[n, page_size], ...]}
# --------------------------------------------------------------------------
def _termination_bound(impl, params):
    for n, page_size in params["pairs"]:
        n, page_size = int(n), int(page_size)
        data = list(range(n))
        calls = {"n": 0}
        out = list(impl.paginate(_cursor_fetch(data, page_size, calls), page_size))
        bound = math.ceil(n / page_size) + 1
        if calls["n"] > bound:
            raise AssertionError(
                f"n={n}, page_size={page_size}: {calls['n']} fetches > bound {bound}")
        if len(out) != n:
            raise AssertionError(f"n={n}, page_size={page_size}: yielded {len(out)} != {n}")


# --------------------------------------------------------------------------
# empty_source — n=0 yields nothing and costs exactly 1 fetch call.
# params: {page_size}
# --------------------------------------------------------------------------
def _empty_source(impl, params):
    page_size = int(params["page_size"])
    calls = {"n": 0}
    out = list(impl.paginate(_cursor_fetch([], page_size, calls), page_size))
    if out:
        raise AssertionError(f"empty source yielded {len(out)} items")
    if calls["n"] != 1:
        raise AssertionError(f"empty source cost {calls['n']} fetches, want exactly 1")


# --------------------------------------------------------------------------
# max_pages_respected — max_pages=k caps fetch calls at k and yields exactly
# the first min(n, k*page_size) items in order. Also pins the k=0 boundary
# (zero fetches) and a k beyond the source (no truncation).
# params: {n, page_size, max_pages}
# --------------------------------------------------------------------------
def _max_pages_respected(impl, params):
    n = int(params["n"])
    page_size = int(params["page_size"])
    max_pages = int(params["max_pages"])
    data = list(range(n))
    for k in (0, max_pages, math.ceil(n / page_size) + 5):
        calls = {"n": 0}
        out = list(impl.paginate(_cursor_fetch(data, page_size, calls), page_size, max_pages=k))
        want = min(n, k * page_size)
        if calls["n"] > k:
            raise AssertionError(f"max_pages={k}: {calls['n']} fetches > max_pages")
        if len(out) != want:
            raise AssertionError(f"max_pages={k}: yielded {len(out)} items, want {want}")
        if out != data[:want]:
            raise AssertionError(f"max_pages={k}: prefix wrong (order/dupes)")


# --------------------------------------------------------------------------
# unstable_source — GOTCHA record (expected: fail). The source mutates
# between fetches (an item is inserted right after the first full page),
# shifting every later cursor: completeness no longer holds. Documents
# scope.not "stable underlying ordering". params: {seed, n, page_size}
# --------------------------------------------------------------------------
def _unstable_source(impl, params):
    seed = int(params["seed"])
    n = int(params["n"])
    page_size = int(params["page_size"])
    if n <= page_size:
        raise AssertionError("params need n > page_size for a mutation to occur")
    data = _shuffled(n, seed)
    original = list(data)
    state = {"mutated": False}

    def fetch(cursor):
        start = 0 if cursor is None else int(cursor)
        chunk = list(data[start:start + page_size])
        if not state["mutated"] and len(chunk) == page_size:
            data.insert(start + page_size, -1)   # tail shifts after page 1
            state["mutated"] = True
        end = start + len(chunk)
        return chunk, (str(end) if end < len(data) else None)

    out = list(impl.paginate(fetch, page_size))
    if out != original:
        raise AssertionError(
            f"unstable source: pagination diverged ({len(out)} items vs "
            f"{len(original)}; the insert shifted the cursor) — stability "
            "required, got mutation")


# --------------------------------------------------------------------------
# rejects_invalid_args — requires c1: page_size < 1 or max_pages < 0 raise
# ValueError eagerly (at call time, before any fetch). params: {}
# --------------------------------------------------------------------------
def _rejects_invalid_args(impl, params):
    noop = _cursor_fetch([], 1)
    for kwargs in ({"page_size": 0}, {"page_size": -3},
                   {"page_size": 5, "max_pages": -1}):
        try:
            impl.paginate(noop, **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"paginate(**{kwargs}) did not raise ValueError")
    # (a lazy-generator impl would return without raising here, so the loop
    # above pins eagerness too: the ValueError must come from the call itself)


CHECKS = {
    "completeness_no_dupes": _completeness_no_dupes,
    "exact_multiple_pages": _exact_multiple_pages,
    "termination_bound": _termination_bound,
    "empty_source": _empty_source,
    "max_pages_respected": _max_pages_respected,
    "unstable_source": _unstable_source,
    "rejects_invalid_args": _rejects_invalid_args,
}

