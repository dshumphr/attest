# Contrast demo: re-derivation vs registry — `semver`

Two transcripts of the same task — *"I need strict semver: parse, compare,
increment"* — in the same registry. One session rebuilds it from
semver.org; the other consults. Same spec, different ledger.

## Part A — without the registry

*Session: "Strict semver. Fine — it's a regex plus a comparison function.
I know this spec."*

The spec is short. The traps are not. Here is what the session writes:

```python
"""Strict semver per semver.org 2.0.0: parse/compare/increment.

Precedence = spec section 11, NOT string ordering: numeric fields by
value; prerelease < release; numeric idents < alnum idents; longer
prefix-set wins on an equal prefix; build metadata never compared.
"""
import re
from dataclasses import dataclass

_IDENT = r"0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*"
_GRAMMAR = re.compile(
    rf"^ (?P<maj>0|[1-9]\d*) \. (?P<min>0|[1-9]\d*) \. (?P<pat>0|[1-9]\d*)"
    rf" (?:-(?P<pre>(?:{_IDENT})(?:\.(?:{_IDENT}))*))?"
    rf" (?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$",
    re.VERBOSE,
)


class SemVerError(ValueError):
    pass


@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    pre: tuple = ()
    build: tuple = ()


def parse(s: str) -> SemVer:
    m = _GRAMMAR.fullmatch(s) if isinstance(s, str) else None
    if m is None:
        raise SemVerError(f"not a strict semver: {s!r}")
    # TRAP #1 — leading zeroes: \d* eats "01.2.3"; the grammar's
    # (0|[1-9]\d*) refuses. parse("01.2.3") must RAISE, not normalize.
    pre = tuple(m.group("pre").split(".")) if m.group("pre") else ()
    build = tuple(m.group("build").split(".")) if m.group("build") else ()
    return SemVer(int(m["maj"]), int(m["min"]), int(m["pat"]), pre, build)


def _ident_key(i: str):
    # Numeric idents compare BY VALUE and rank below alnum: this key is
    # where "beta.2" < "beta.11" actually lives.
    return (0, int(i), "") if i.isdecimal() else (1, 0, i)


def compare(a: SemVer, b: SemVer) -> int:
    # TRAP #2 — the classic: string-compare the canonical form and
    # "1.0.0-beta.11" < "1.0.0-beta.2" ('1' < '2') — a tidy sort-key
    # one-liner silently reorders the prerelease line.
    for x, y in ((a.major, b.major), (a.minor, b.minor), (a.patch, b.patch)):
        if x != y:
            return -1 if x < y else 1
    if not a.pre and not b.pre:
        return 0                      # TRAP #3 — build never compared:
    if not a.pre:                     # "1.0.0+sha.1" == "1.0.0+sha.2"
        return 1                      # by precedence; identity differs.
    if not b.pre:
        return -1
    for xi, yi in zip(a.pre, b.pre):
        kx, ky = _ident_key(xi), _ident_key(yi)
        if kx != ky:
            return -1 if kx < ky else 1
    return (len(a.pre) > len(b.pre)) - (len(a.pre) < len(b.pre))


def increment(v: SemVer, kind: str) -> SemVer:
    if kind == "major":
        return SemVer(v.major + 1, 0, 0)
    if kind == "minor":
        return SemVer(v.major, v.minor + 1, 0)
    if kind == "patch":
        return SemVer(v.major, v.minor, v.patch + 1)
    raise SemVerError(f"kind must be major/minor/patch, got {kind!r}")
```

All three traps are annotated here — but annotations don't run. The classic
failure ships the unannotated version: `compare` as a lexicographic string
compare (beta.11 before beta.2), or `\d+` in the grammar (leading zeroes
silently normalized). Both pass every test that doesn't think to look.

So the session writes the tests that would catch them, from the spec:

```python
def test_spec_chain():
    """The semver.org 2.0.0 section 11.4 example chain, both directions."""
    chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
             "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
    for lo, hi in zip(chain, chain[1:]):
        assert compare(parse(lo), parse(hi)) == -1
        assert compare(parse(hi), parse(lo)) == 1


def test_traps():
    assert compare(parse("1.0.0+sha.1"), parse("1.0.0+sha.2")) == 0
    for bad in ["01.2.3", "1.2", "v1.2.3", "1.2.3-", "1.2.3-a..b"]:
        try: parse(bad); assert False, bad
        except SemVerError: pass
    nv = increment(parse("1.2.3-rc.1+b"), "patch")
    assert (nv.major, nv.minor, nv.patch, nv.pre, nv.build) == (1, 2, 4, (), ())
```

*Self-review pass: "numeric idents wider than int? non-str input?" — more
tests, more minutes, and §11 compliance is only as trustworthy as that
afternoon's attention.*

**Cost of Part A:** 76 lines of implementation plus 16 lines of tests,
and a silent-failure surface — the lexicographic shortcut in `compare` is
*shorter* than the spec-faithful version and still passes a total-order
check (a total order is still a total order; it's just the wrong one).

## Part B — with the registry

*Same session, same goal.*

**Step 1 — does this guarantee already exist?** Stage-one search on the
registry's search surface:

```console
$ cd /home/danh/src/attest && grep -n semver index.json
53:      "name": "semver",
57:      "summary": "Strict semver per semver.org 2.0.0: parse/compare/increment. compare is a total order with build metadata ignored (proof: contract.antt); parse is strict \u2014 X.Y.Z only, no leading zeroes; increment drops pre/build. No range support.",
58:      "scope_applies": "single-threaded in-process use; canonical strict semver strings; precedence exactly per semver.org 2.0.0 section 11",
```

One hit-set, one package. **Step 2 — read the manifest**
(`packages/semver/manifest.json`), verbatim:

- **tier:** `"tier": "contracted"` — the headline contract here is
  *proof-cited*, not merely harness-checked.
- **the contract that carries the weight** (c2, of three, and the only
  `"checked": "proof"` in the registry):
  `{"id": "c2", "kind": "ensures", "text": "compare(a, b) in {-1, 0, 1} and is a total order (reflexive, antisymmetric, transitive; build metadata ignored) — see contract.antt", "checked": "proof"}`
- **envelope:** `"p50 ~1.7 us, p99 ~2.6 us (~500k parses/s)"` on workload
  `"1e5 parses cycling the 200-string review corpus (release/prerelease/build
  mix); per-call perf_counter_ns timing"`, measured on `"archdesk, CPython
  3.14.7"`, 2026-12-19.
- **scope.not:** `"range/comparator queries (>=, ^, ~); loose parsing
  (leading zeroes, 'v' prefix); build-metadata comparison; sort-key helper"`
- **gotchas**, all four verbatim:
  1. `"No range support: range/comparator queries raise NotImplementedError — review r7 is a gotcha record that must keep failing"`
  2. `"compare ignores build metadata per spec: '1.0.0+a' == '1.0.0+b' — equal by precedence, unequal by identity"`
  3. `"Leading zeroes are rejected, not normalized: parse('01.2.3') raises SemVerError — strictness is the point"`
  4. `"increment drops pre/build: increment(parse('1.2.3-rc.1+b'), 'patch') is 1.2.4, not 1.2.4-rc.1+b"`

That is the entire cost of trust: ~50 lines of JSON, no impl read.

**Step 3 — run the gate, don't trust the manifest:**

```console
$ cd /home/danh/src/attest && python3 harness/run.py --only semver
OK  semver                 v0.1.0 gv1  tier=contracted       reviews=7  fresh=7 stale=0  2/7 red on broken
gate: 1/1 packages green
```

Seven fresh reviews replayed to their recorded results, and `2/7 red on
broken` is *falsification parity*: `impl_broken.py` is Part A's trap #2 —
identical grammar and increment, but `compare` is a lexicographic string
compare of the canonical form — and review `r4`'s `prerelease_precedence`
check (the §11.4 chain, in *both* directions) is what catches it:
`beta.2 < beta.11` by value, not by ASCII. The other red, `r7`, fails *by
design* — the gotcha record for no-range-support. A harness that cannot go
red is a harness nobody trusts.

**Step 4 — use it.** The whole integration:

```python
from impl import parse, compare, increment

assert compare(parse("1.0.0-beta.2"), parse("1.0.0-beta.11")) == -1  # §11.3, by value
assert compare(parse("1.0.0+sha.1"),  parse("1.0.0+sha.2"))  == 0    # build ignored
assert str(increment(parse("1.2.3-rc.1+b"), "minor")) == "1.3.0"     # pre/build dropped
try: parse("01.2.3")
except SemVerError: pass                                            # strict: rejects
```

**Step 5 — leave a review.** The session's adoption smoke test — the §11.4
chain from Step 4 — goes into `reviews.jsonl` as one JSONL line (*shape,
not content*), replayable by any future session:

```jsonl
{"id": "r8", "author": "omp:session-2026-12-19-contrast-demo", "pinned": "0.1.0", "workload": {"shape": "the adopting session's own smoke assertions: beta.2 < beta.11 by value, build ignored, increment drops pre/build", "note": "deterministic; the semver.org 11.4 chain, replayed as usage evidence"}, "check": "prerelease_precedence", "params": {"chain": ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]}, "expected": "pass", "note": "usage smoke: the spec chain re-verified by the adopting session"}
```

(Replayed green against `impl.py` before being shown.)

## Part C — the cost ledger

| | Part A — re-derivation | Part B — registry |
|---|---|---|
| First move | Open a blank file | `grep -n semver index.json` → one package |
| Lines written | 76 (impl) + 16 (tests) | 6 (integration) + 1 (review JSONL line) |
| Tests | Hand-rolled; coverage = what the author thought to test | Replayed evidence: 7 reviews — 200-string corpus, 25 malformations, full n³ transitivity + 500 seeded pairs, the §11.4 chain |
| Verification | Self-reviewed; all three traps avoided by *attention* | Gate-green: 7/7 fresh replays + falsification parity (2/7 red on broken) |
| Persistence | Session ends, knowledge goes with it | Gotchas + reviews persist; `r7` keeps failing *by design* to document no-range-support |

**Compounding.** The `r8` line joins `r1`–`r7` in `reviews.jsonl`, and every
future `python3 harness/run.py` replays it — the gate's count moves to 8 and
the chain keeps being re-verified whether or not anyone remembers semver.org
§11.4. Each session's usage becomes the next session's pooled test —
evidence accumulates in the registry, not in somebody's scrollback.

The spec is 76 lines to re-derive and 50 to read. The part neither buys is
trust that survives the session — that lives in the gate.