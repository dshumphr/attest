"""Harness checks for the semver package (spec/review.md interface).

CHECKS maps name -> (impl, params) -> None: pass = return, fail = raise.
The impl arrives through the argument; nothing here imports a global impl.
Deterministic under fixed params (RNG is seeded from params).
"""
import random

CHECKS = {}


def _require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def _parse_accepts_valid(impl, params):
    """Every string parses; round-trip str(parse(s)) == s; fields well-typed."""
    strings = params["strings"]
    _require(bool(strings), "empty corpus")
    for s in strings:
        v = impl.parse(s)
        _require(
            isinstance(v.major, int) and isinstance(v.minor, int)
            and isinstance(v.patch, int),
            f"non-int numeric fields for {s!r}",
        )
        _require(str(v) == s, f"round-trip broke: {s!r} -> {str(v)!r}")


def _parse_rejects_invalid(impl, params):
    """Every string raises ValueError (SemVerError subclasses it)."""
    strings = params["strings"]
    _require(bool(strings), "empty corpus")
    for s in strings:
        try:
            impl.parse(s)
        except ValueError:
            continue
        raise AssertionError(f"parse({s!r}) should have raised ValueError")


def _compare_total_order(impl, params):
    """Reflexive, antisymmetric, transitive over the corpus + seeded pairs.

    Full transitivity over ALL ordered triples (n^3) is checked without
    n^3 compare calls: the n^2 compare matrix is lifted to bitsets, then
    transitivity "(i<=j and j<=k) => i<=k" becomes le[j] subset-of le[i]
    for every i <= j. Also checks compare(a,b) == 0 exactly when the
    build-blind identity (major, minor, patch, pre) matches.
    """
    corpus = [impl.parse(s) for s in params["corpus"]]
    n = len(corpus)
    _require(n >= 2, "corpus too small")
    M = [[impl.compare(a, b) for b in corpus] for a in corpus]
    for i in range(n):
        for j in range(n):
            _require(M[i][j] in (-1, 0, 1),
                     f"compare returned {M[i][j]!r} outside {{-1, 0, 1}}")
    # reflexive
    for i in range(n):
        _require(M[i][i] == 0, f"not reflexive at corpus[{i}]")
    # antisymmetric + build-blind equality class
    for i in range(n):
        for j in range(i + 1, n):
            _require(M[i][j] == -M[j][i],
                     f"antisymmetry broken: {i},{j} -> {M[i][j]},{M[j][i]}")
            if M[i][j] == 0:
                ki = (corpus[i].major, corpus[i].minor, corpus[i].patch,
                      corpus[i].pre)
                kj = (corpus[j].major, corpus[j].minor, corpus[j].patch,
                      corpus[j].pre)
                _require(ki == kj,
                         f"compare==0 for differing versions: "
                         f"{params['corpus'][i]!r} vs {params['corpus'][j]!r}")
    # transitive over every ordered triple, via bitsets
    le = [0] * n  # le[i]: bitset of k with corpus[i] <= corpus[k]
    for i in range(n):
        mask = 0
        for k in range(n):
            if M[i][k] <= 0:
                mask |= 1 << k
        le[i] = mask
    for j in range(n):
        gj = le[j]
        for i in range(n):
            if M[i][j] <= 0:
                _require(
                    (gj & ~le[i]) == 0,
                    f"transitivity broken around corpus[{i}] <= "
                    f"corpus[{j}]: {params['corpus'][i]!r} <= "
                    f"{params['corpus'][j]!r} does not imply "
                    f"corpus[{i}] <= all successors of {j}",
                )
    # seeded random pairs: fresh calls, both directions, plus transitivity
    # through a random third element.
    rng = random.Random(int(params.get("seed", 0)))
    for _ in range(int(params.get("random_pairs", 0))):
        i, j, k = rng.randrange(n), rng.randrange(n), rng.randrange(n)
        c1 = impl.compare(corpus[i], corpus[j])
        c2 = impl.compare(corpus[j], corpus[i])
        _require(c1 == -c2, f"seeded antisymmetry broken at ({i},{j})")
        c3 = impl.compare(corpus[j], corpus[k])
        c4 = impl.compare(corpus[i], corpus[k])
        if c1 <= 0 and c3 <= 0:
            _require(c4 <= 0, f"seeded transitivity broken at ({i},{j},{k})")


def _prerelease_precedence(impl, params):
    """Each adjacent pair in the chain strictly ascends, both directions."""
    chain = params["chain"]
    _require(len(chain) >= 2, "chain too short")
    vs = [impl.parse(s) for s in chain]
    for a_s, b_s, a, b in zip(chain, chain[1:], vs, vs[1:]):
        _require(impl.compare(a, b) == -1, f"expected {a_s} < {b_s}")
        _require(impl.compare(b, a) == 1, f"expected {b_s} > {a_s}")


def _build_metadata_ignored(impl, params):
    """Pairs differing only in build metadata compare equal, both ways."""
    pairs = params["pairs"]
    _require(bool(pairs), "empty pairs")
    for x, y in pairs:
        a, b = impl.parse(x), impl.parse(y)
        _require(impl.compare(a, b) == 0, f"expected {x!r} == {y!r}")
        _require(impl.compare(b, a) == 0, f"expected {y!r} == {x!r}")


def _increment_rollover(impl, params):
    """Bump the right field, reset lower fields, drop pre/build.

    Bad kinds must raise. Verified via the string form of the result.
    """
    cases = params["cases"]
    _require(bool(cases), "empty cases")
    for v, kind, expected in cases:
        got = impl.increment(impl.parse(v), kind)
        _require(str(got) == expected,
                 f"increment({v!r}, {kind!r}) = {str(got)!r}, want {expected!r}")
        _require(not got.pre and not got.build,
                 f"increment({v!r}, {kind!r}) kept pre/build")
    for kind in params.get("bad_kinds", []):
        try:
            impl.increment(impl.parse("1.2.3"), kind)
        except ValueError:
            continue
        raise AssertionError(f"increment with bad kind {kind!r} should raise")


def _range_support(impl, params):
    """Gotcha record: comparator/range queries are out of scope."""
    raise NotImplementedError(
        "range queries out of scope (manifest gotchas: no range support)"
    )


CHECKS = {
    "parse_accepts_valid": _parse_accepts_valid,
    "parse_rejects_invalid": _parse_rejects_invalid,
    "compare_total_order": _compare_total_order,
    "prerelease_precedence": _prerelease_precedence,
    "build_metadata_ignored": _build_metadata_ignored,
    "increment_rollover": _increment_rollover,
    "range_support": _range_support,
}