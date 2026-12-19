# semver

Strict semantic versioning per [semver.org 2.0.0](https://semver.org). Parse,
compare, increment — with the guarantees recorded, checked, and falsifiable.

**Tier:** `contracted` (v0.1.0, guarantee_version 1). Contracts c1–c3 in
`manifest.json`; the total-order proof is cited from `contract.antt`
(cite-only per ledger D6 — no AnTT checker yet). Stdlib only.

## Usage

```python
from impl import parse, compare, increment

v = parse("1.2.3-rc.1+build.5")
v.major, v.minor, v.patch          # 1 2 3
v.pre, v.build                     # ('rc', '1')  ('build', '5')

compare(parse("1.0.0-beta.2"), parse("1.0.0-beta.11"))   # -1  (2 < 11 by value)
compare(parse("1.0.0+sha.1"),  parse("1.0.0+sha.2"))     #  0  (build ignored)
compare(parse("1.0.0-rc.1"),   parse("1.0.0"))           # -1  (pre < release)

increment(parse("1.2.3-rc.1+b"), "minor")   # 1.3.0  (pre/build dropped)
increment(parse("0.9.9"), "major")          # 1.0.0

parse("01.2.3")      # SemVerError: not a strict semver: '01.2.3'
increment(parse("1.2.3"), "premajor")
                     # SemVerError: kind must be one of ('major', 'minor', 'patch')
```

## API

| Function | Signature | Notes |
|---|---|---|
| `parse` | `(s: str) -> SemVer` | Strict grammar; raises `SemVerError` (a `ValueError`) |
| `compare` | `(a: SemVer, b: SemVer) -> -1\|0\|1` | Build metadata ignored |
| `increment` | `(v: SemVer, kind) -> SemVer` | `kind` ∈ `major`/`minor`/`patch`; drops pre/build |

`SemVer` is a frozen dataclass: `major, minor, patch, pre, build` (pre/build
are dot-split tuples). `str(v)` round-trips: `str(parse(s)) == s`.

## Precedence rules (semver.org §11)

1. Compare `major`, `minor`, `patch` numerically.
2. A prerelease ranks **below** its release (`1.0.0-rc.1 < 1.0.0`).
3. Prerelease identifiers: numeric identifiers rank below alphanumeric;
   numeric compare **by value** (`beta.2 < beta.11`), alphanumeric by ASCII.
4. A larger identifier set outranks a smaller one when the common prefix is
   equal (`alpha < alpha.1`).
5. Build metadata never affects precedence.

## Guarantees (manifest contracts)

- **c1** (*requires*, checked by harness): `parse` accepts exactly the
  strict grammar — `X.Y.Z`, optional `-pre`, optional `+build`, no leading
  zeroes in numeric identifiers. Enforced by reviews r1 (200-string corpus,
  round-trip) and r2 (25 malformations).
- **c2** (*ensures*, **proof** — see `contract.antt`): `compare` returns
  `-1|0|1` and is a total order — reflexive, antisymmetric, transitive —
  with build metadata ignored. The proof artifact defines a key function
  (numeric field, pre-vs-release rank, identifier key, length) and cites
  lexicographic linearity; review r3 re-checks every law mechanically
  (full n³ transitivity over the corpus + 500 seeded random pairs).
- **c3** (*ensures*, checked by harness): `increment` bumps exactly one
  numeric field, resets lower fields, and drops pre/build. Review r6.

## Envelope

Parse throughput, measured (not guessed): **p50 ≈ 1.7 µs, p99 ≈ 2.6 µs**
(~500k parses/s) for 1e5 parses cycling the 200-string review corpus.
archdesk, CPython 3.14.7, 2026-12-19.

## Gotchas

- **No range support.** Comparator/range queries (`>=1.2`, `^1.2.3`, `~1.2`)
  are out of scope; check `range_support` raises `NotImplementedError` and
  review r7 keeps that failure green-as-gotcha.
- **Build ignored in compare, per spec.** `1.0.0+a == 1.0.0+b` — equal by
  precedence, unequal by identity (`v.build` differs).
- **Leading zeroes are rejected, not normalized.** `parse("01.2.3")` raises;
  strictness is the point (the ecosystem's classic footgun).
- **`increment` drops pre/build.** `1.2.3-rc.1+b` patched is `1.2.4`.

## Evidence

| Review | Check | Expected | Establishes |
|---|---|---|---|
| r1 | `parse_accepts_valid` | pass | 200-string corpus parses + round-trips |
| r2 | `parse_rejects_invalid` | pass | 25 malformations rejected |
| r3 | `compare_total_order` | pass | total-order laws over corpus + seeded pairs |
| r4 | `prerelease_precedence` | pass | the semver.org §11.4 chain, both directions |
| r5 | `build_metadata_ignored` | pass | build-only differences compare 0 |
| r6 | `increment_rollover` | pass | all three bumps + bad-kind raises |
| r7 | `range_support` | **fail** | gotcha record: ranges out of scope |

Falsification: `impl_broken.py` (lexicographic string compare) passes r1–r3,
r5–r6 but **fails r4** — `beta.11 < beta.2` lexicographically, `beta.2 <
beta.11` by spec. The gate's red comes from a real precedence bug, not a
tautological harness.

## Verification

```sh
cd /tmp/attest && python3 harness/run.py --only semver   # gate: OK, 1+ red on broken
```

The gate replays every review against `impl.py` and `impl_broken.py`,
validates the manifest, and checks falsification parity.