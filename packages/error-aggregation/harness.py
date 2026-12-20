"""Runnable checks for error-aggregation.

Contract (spec/review.md): each check is (impl, params) -> None;
pass = return, fail = raise. No global impl import — everything arrives
via the `impl` module argument (which exposes AggregatedErrors and
aggregate). Deterministic under fixed params; every RNG is seeded here.

Stream shape shared by the checks: `_make_stream(seed, n, k)` raises n
exception instances drawn from k distinct types (sampled without
replacement from TYPE_POOL) with messages from a small pool, so message
collisions across types occur — the shape the gotchas are about. Errors
are raised and caught once so each carries a real __traceback__.
"""
import random

TYPE_POOL = (ValueError, KeyError, TypeError, RuntimeError, OSError,
             ZeroDivisionError)
MSG_POOL = ("timeout", "bad input", "disk full", "net down", "oops",
            "io error")


def _raised(exc):
    """Attach a real traceback to `exc` and return the same instance."""
    try:
        raise exc
    except BaseException:
        pass
    return exc


def _make_stream(seed, n, k):
    """n seeded exceptions over k distinct types (k <= len(TYPE_POOL))."""
    rng = random.Random(seed)
    types = rng.sample(TYPE_POOL, k)
    return [_raised(types[rng.randrange(k)](MSG_POOL[rng.randrange(len(MSG_POOL))]))
            for _ in range(n)]


# --- groupers used by custom_grouper and seeded_fuzz ----------------------
def _message_grouper(exc):
    return str(exc)


def _prefix_grouper(exc):
    return str(exc).split(":", 1)[0]


def _type_message_grouper(exc):
    return (type(exc).__name__, str(exc))


GROUPERS = {
    "type": None,                        # the default: type(exc)
    "message": _message_grouper,
    "prefix": _prefix_grouper,
    "type_and_message": _type_message_grouper,
}


def _keyof(grouper, exc):
    return type(exc) if grouper is None else grouper(exc)


def _label(key):
    return key.__name__ if isinstance(key, type) else str(key)


def _oracle(stream, grouper):
    """Independent first-seen oracle: {key: (first_index, count, first_exc)}."""
    out = {}
    for i, exc in enumerate(stream):
        k = _keyof(grouper, exc)
        if k in out:
            out[k][1] += 1
        else:
            out[k] = [i, 1, exc]
    return out


# --------------------------------------------------------------------------
# completeness_one_group_each — every error counted exactly once: groups
# partition the stream by key (unique keys, exact per-key counts, total n).
# params: {seed, n, k}
# --------------------------------------------------------------------------
def _completeness_one_group_each(impl, params):
    stream = _make_stream(int(params["seed"]), int(params["n"]),
                          int(params["k"]))
    agg = impl.AggregatedErrors.from_stream(stream)
    want = _oracle(stream, None)
    keys = [g.key for g in agg.groups]
    if len(keys) != len(set(keys)):
        raise AssertionError("duplicate group keys — errors in >1 group")
    if set(keys) != set(want):
        raise AssertionError(
            f"key mismatch: got {sorted(map(_label, keys))}, "
            f"want {sorted(map(_label, want.keys()))}")
    for g in agg.groups:
        if g.count != want[g.key][1]:
            raise AssertionError(
                f"{_label(g.key)}: count {g.count} != {want[g.key][1]}")
    if sum(g.count for g in agg.groups) != len(stream):
        raise AssertionError("sum(count) != stream length")
    if agg.total != len(stream):
        raise AssertionError(f"total {agg.total} != {len(stream)}")


# --------------------------------------------------------------------------
# first_seen_order — groups come out ordered by first occurrence, verified
# against an oracle computed from the stream, plus the review's recorded
# order (which must agree — a stale recording is itself a failure).
# params: {seed, n, k, recorded_order?: [key names]}
# --------------------------------------------------------------------------
def _first_seen_order(impl, params):
    stream = _make_stream(int(params["seed"]), int(params["n"]),
                          int(params["k"]))
    agg = impl.AggregatedErrors.from_stream(stream)
    want = _oracle(stream, None)  # {type: (first_index, count, exc)}
    want_order = sorted(want, key=lambda t: want[t][0])
    got = [_label(g.key) for g in agg.groups]
    if got != list(map(_label, want_order)):
        raise AssertionError(f"order {got} != first-seen {list(map(_label, want_order))}")
    rec = params.get("recorded_order")
    if rec is not None:
        if list(rec) != list(map(_label, want_order)):
            raise AssertionError("recorded_order drifted from the seeded stream")
        if got != list(rec):
            raise AssertionError(f"impl order {got} != recorded {list(rec)}")
    for g in agg.groups:
        if g.first_seen != want[g.key][0]:
            raise AssertionError(
                f"{_label(g.key)}: first_seen {g.first_seen} != "
                f"{want[g.key][0]}")


# --------------------------------------------------------------------------
# first_instance_retained — group.exc IS the first instance raised for that
# key, by identity (`is`), and first_seen points at its stream position.
# params: {seed, n, k}
# --------------------------------------------------------------------------
def _first_instance_retained(impl, params):
    stream = _make_stream(int(params["seed"]), int(params["n"]),
                          int(params["k"]))
    agg = impl.AggregatedErrors.from_stream(stream)
    want = _oracle(stream, None)
    if len(agg.groups) != len(want):
        raise AssertionError(f"{len(agg.groups)} groups != {len(want)} keys")
    for g in agg.groups:
        pos, _, first_exc = want[g.key]
        if g.exc is not first_exc:
            raise AssertionError(
                f"{_label(g.key)}: group.exc is not the first instance "
                f"(pos {pos}) by identity")
        if g.first_seen != pos:
            raise AssertionError(
                f"{_label(g.key)}: first_seen {g.first_seen} != {pos}")


# --------------------------------------------------------------------------
# custom_grouper — a caller-supplied grouper (message-prefix grouping)
# partitions the stream: groups by first-seen prefix, exact counts, first
# instance by identity, and to_report() carries one correctly labelled line
# per prefix. params: {seed, n, prefixes: [str, ...]}
# --------------------------------------------------------------------------
def _custom_grouper(impl, params):
    seed, n = int(params["seed"]), int(params["n"])
    prefixes = list(params["prefixes"])
    rng = random.Random(seed)
    details = ("read failed", "write failed", "connect reset", "slow retry")
    stream = [_raised(ValueError(f"{rng.choice(prefixes)}: {rng.choice(details)}"))
              for _ in range(n)]
    agg = impl.AggregatedErrors.from_stream(stream, grouper=_prefix_grouper)
    want = _oracle(stream, _prefix_grouper)
    want_order = sorted(want, key=lambda p: want[p][0])
    got = [g.key for g in agg.groups]
    if got != want_order:
        raise AssertionError(f"prefix order {got} != {want_order}")
    lines = agg.to_report().splitlines()
    if len(lines) != len(want):
        raise AssertionError(f"report has {len(lines)} lines, want {len(want)}")
    for g, line in zip(agg.groups, lines):
        pos, count, first_exc = want[g.key]
        if g.count != count:
            raise AssertionError(f"{g.key}: count {g.count} != {count}")
        if g.exc is not first_exc:
            raise AssertionError(f"{g.key}: wrong first instance")
        if not line.startswith(f"{count} \u00d7 {g.key}: "):
            raise AssertionError(f"report line not '<N> \\u00d7 <Key>: ...': {line!r}")
        if not line.endswith(str(first_exc)):
            raise AssertionError(f"report line missing first message: {line!r}")


# --------------------------------------------------------------------------
# empty_stream — an empty iterable (list and exhausted generator) yields no
# groups, total 0, and an empty report without crashing. params: {}
# --------------------------------------------------------------------------
def _empty_stream(impl, params):
    for it in ([], (x for x in [])):
        agg = impl.AggregatedErrors.from_stream(it)
        if len(agg.groups) != 0:
            raise AssertionError(f"empty stream produced {len(agg.groups)} groups")
        if agg.total != 0:
            raise AssertionError(f"empty stream total {agg.total} != 0")
        report = agg.to_report()          # must not crash
        if report.strip() != "":
            raise AssertionError(f"empty stream report not empty: {report!r}")


# --------------------------------------------------------------------------
# seeded_fuzz — random streams (n, k) crossed with every grouper in
# GROUPERS; all invariants must hold: partition (unique keys, sum(count)
# == n), first-seen order, first-instance identity, report line count.
# params: {seed, trials}
# --------------------------------------------------------------------------
def _seeded_fuzz(impl, params):
    base, trials = int(params["seed"]), int(params["trials"])
    names = sorted(GROUPERS)
    for t in range(trials):
        rng = random.Random(base * 1000 + t)
        n = rng.randrange(0, 150)
        k = rng.randrange(1, len(TYPE_POOL) + 1)
        gname = names[t % len(names)]
        grouper = GROUPERS[gname]
        stream = _make_stream(base + t, n, k)
        tag = f"trial {t} ({gname}, n={n}, k={k})"
        agg = impl.AggregatedErrors.from_stream(stream, grouper=grouper)
        want = _oracle(stream, grouper)
        keys = [g.key for g in agg.groups]
        if len(keys) != len(set(keys)):
            raise AssertionError(f"{tag}: duplicate group keys")
        if len(keys) != len(want):
            raise AssertionError(f"{tag}: {len(keys)} groups != {len(want)} keys")
        if sum(g.count for g in agg.groups) != n:
            raise AssertionError(f"{tag}: sum(count) != {n}")
        if agg.total != n:
            raise AssertionError(f"{tag}: total {agg.total} != {n}")
        want_order = sorted(want, key=lambda key: want[key][0])
        if keys != want_order:
            raise AssertionError(f"{tag}: order {keys} != first-seen {want_order}")
        for g in agg.groups:
            pos, count, first_exc = want[g.key]
            if g.count != count or g.first_seen != pos or g.exc is not first_exc:
                raise AssertionError(f"{tag}: group {g!r} wrong vs {(pos, count)}")
        if len(agg.to_report().splitlines()) != len(want):
            raise AssertionError(f"{tag}: report line count != group count")


# --------------------------------------------------------------------------
# trace_retention_all — GOTCHA record (expected: fail). Every instance's
# traceback should survive aggregation. It does not, by design: only the
# FIRST instance per group is retained, so every later instance's
# __traceback__ is unreachable through the aggregate. params: {seed, n, k}
# --------------------------------------------------------------------------
def _trace_retention_all(impl, params):
    stream = _make_stream(int(params["seed"]), int(params["n"]),
                          int(params["k"]))
    agg = impl.AggregatedErrors.from_stream(stream)
    exposed = {id(g.exc) for g in agg.groups}
    lost = [i for i, e in enumerate(stream)
            if id(e) not in exposed or e.__traceback__ is None]
    if lost:
        raise AssertionError(
            f"{len(lost)}/{len(stream)} instances' tracebacks unreachable "
            f"through the aggregate (only the first per group is kept)")
    # (sanity: the ones that ARE kept must really carry tracebacks)


CHECKS = {
    "completeness_one_group_each": _completeness_one_group_each,
    "first_seen_order": _first_seen_order,
    "first_instance_retained": _first_instance_retained,
    "custom_grouper": _custom_grouper,
    "empty_stream": _empty_stream,
    "seeded_fuzz": _seeded_fuzz,
    "trace_retention_all": _trace_retention_all,
}
