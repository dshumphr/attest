"""Strict semantic versioning per semver.org 2.0.0. Stdlib only.

API:
    parse(s) -> SemVer            strict X.Y.Z[-pre][+build] grammar
    compare(a, b) -> -1|0|1       total order; build metadata ignored
    increment(v, kind) -> SemVer  kind in {"major", "minor", "patch"};
                                  the bumped version drops pre/build

Guarantees (manifest contracts c1..c3, tier "contracted"):
  - c1 requires: parse accepts exactly the strict grammar
    (numeric identifiers carry no leading zeroes).
  - c2 ensures:  compare is a total order on SemVer (see contract.antt).
  - c3 ensures:  increment bumps exactly one numeric field and clears
    pre/build per spec.
"""
import re
from dataclasses import dataclass
from typing import Tuple

_IDENT = r"0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*"

_GRAMMAR = re.compile(
    rf"""
    ^ (?P<major>0|[1-9]\d*) \.
      (?P<minor>0|[1-9]\d*) \.
      (?P<patch>0|[1-9]\d*)
      (?: - (?P<pre>
            (?:{_IDENT})
            (?:\.(?:{_IDENT}))*
          ) )?
      (?: \+ (?P<build>
            [0-9A-Za-z-]+ (?:\.[0-9A-Za-z-]+)*
          ) )?
    $
    """,
    re.VERBOSE,
)

_KINDS = ("major", "minor", "patch")


class SemVerError(ValueError):
    """Bad input to parse() or an unknown kind to increment()."""


@dataclass(frozen=True)
class SemVer:
    """A parsed, canonical semantic version. pre/build are dot-split tuples."""

    major: int
    minor: int
    patch: int
    pre: Tuple[str, ...] = ()
    build: Tuple[str, ...] = ()

    def __str__(self) -> str:
        s = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            s += "-" + ".".join(self.pre)
        if self.build:
            s += "+" + ".".join(self.build)
        return s


def parse(s: str) -> SemVer:
    """Parse a strict semver string. Raises SemVerError otherwise."""
    if not isinstance(s, str):
        raise SemVerError(f"expected str, got {type(s).__name__}")
    m = _GRAMMAR.fullmatch(s)
    if m is None:
        raise SemVerError(f"not a strict semver: {s!r}")
    pre = tuple(m.group("pre").split(".")) if m.group("pre") else ()
    build = tuple(m.group("build").split(".")) if m.group("build") else ()
    return SemVer(
        int(m.group("major")),
        int(m.group("minor")),
        int(m.group("patch")),
        pre,
        build,
    )


def compare(a: SemVer, b: SemVer) -> int:
    """-1 if a < b, 0 if equal, 1 if a > b. Build metadata is ignored."""
    for x, y in ((a.major, b.major), (a.minor, b.minor), (a.patch, b.patch)):
        if x != y:
            return -1 if x < y else 1
    if a.pre and b.pre:
        return _compare_pre(a.pre, b.pre)
    if a.pre:
        return -1  # prerelease ranks below release
    if b.pre:
        return 1
    return 0


def _compare_pre(x: Tuple[str, ...], y: Tuple[str, ...]) -> int:
    for xs, ys in zip(x, y):
        xn, yn = xs.isdigit(), ys.isdigit()
        if xn and yn:
            if xs != ys:
                return -1 if int(xs) < int(ys) else 1  # numeric: by value
        elif xn:
            return -1  # numeric identifiers rank below alphanumeric
        elif yn:
            return 1
        elif xs != ys:
            return -1 if xs < ys else 1  # alphanumeric: ASCII lexicographic
    # Common identifiers equal: the shorter set ranks lower.
    if len(x) != len(y):
        return -1 if len(x) < len(y) else 1
    return 0


def increment(v: SemVer, kind: str) -> SemVer:
    """Bump major/minor/patch; reset the lower fields; drop pre and build."""
    if kind == "major":
        return SemVer(v.major + 1, 0, 0, (), ())
    if kind == "minor":
        return SemVer(v.major, v.minor + 1, 0, (), ())
    if kind == "patch":
        return SemVer(v.major, v.minor, v.patch + 1, (), ())
    raise SemVerError(f"kind must be one of {_KINDS}, got {kind!r}")