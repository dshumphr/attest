"""Plausible-but-wrong variant (falsification parity, taxonomy rule 2).

Identical grammar and increment; the *compare* is a plain lexicographic
string comparison of the canonical X.Y.Z[-pre] form (build ignored).

It passes parse/reject, total-order, and build-ignored checks — a total
order is still a total order — but fails prerelease_precedence:
lexicographically "1.0.0-beta.11" < "1.0.0-beta.2" (because '1' < '2'),
while semver says beta.2 < beta.11 because numeric identifiers compare
by value.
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


class SemVerError(ValueError):
    """Bad input to parse() or an unknown kind to increment()."""


@dataclass(frozen=True)
class SemVer:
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


def _canonical(v: SemVer) -> str:
    """X.Y.Z[-pre], build dropped — the string this variant orders by."""
    s = f"{v.major}.{v.minor}.{v.patch}"
    if v.pre:
        s += "-" + ".".join(v.pre)
    return s


def compare(a: SemVer, b: SemVer) -> int:
    ca, cb = _canonical(a), _canonical(b)
    if ca == cb:
        return 0
    return -1 if ca < cb else 1


def increment(v: SemVer, kind: str) -> SemVer:
    if kind == "major":
        return SemVer(v.major + 1, 0, 0, (), ())
    if kind == "minor":
        return SemVer(v.major, v.minor + 1, 0, (), ())
    if kind == "patch":
        return SemVer(v.major, v.minor, v.patch + 1, (), ())
    raise SemVerError(f"kind must be one of major/minor/patch, got {kind!r}")