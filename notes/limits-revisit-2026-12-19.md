# Limits revisit — 2026-12-19 (P5 memo)

Written against real numbers, per the limits ledger's inequalities. Verdict per limit: **HOLDING / WATCH / BREACH**.

## 1. Byproduct capture — WATCH

Reviews grew 35 → 57 (+22), but every addition was authored *inside a build or demo session*. Byproduct capture — usage that emits a review without being asked — has **zero instances** so far. `tools/measure_adoption.py` now tiers sessions (mention ⊂ confirmed  reviewed) to measure exactly this.
**Threshold:** if the REVIEWED cohort is still empty after the next two cohorts, capture friction is the problem, not the corpus — fix the write path (helper command), not the format.

## 2. Falsification parity — HOLDING

Mechanical and continuous: 2–6 reds per broken variant across 8 packages; conformance (deterministic double-run, orphan-check coverage, gotcha signal) green on every gate. Zero tier rollbacks to date. The one unfalsified claim class is tier 5 (cite-only) — see AnTT probe below.

## 3. Incremental replay — HOLDING at this scale

Full gate (8 packages, 57 reviews, conformance doubling) runs in seconds. Breach threshold: gate beyond ~30s, or review count ×10 — at which point diff-scoped reruns enter the design.

## 4. Sublinear dedupe — HOLDING (insurance, not yet load-bearing)

`dedupe_canon` indexes 42 gotchas. Exact-dup groups inside canon: **0**. Near-pairs: 5, all *cross-artifact* phrasing variants (canon entry ↔ manifest prose) — **decision: no merges**, because `spec/canonicalization.md` keeps manifests as human prose and canon as the machine index; a cross-artifact near-pair is confirmation, not redundancy. Arrivals route through signatures, so merge cost stays flat by construction.
**Threshold:** two consecutive within-canon exact-dup groups = the layer is paying for itself; until then it is insurance and stays cheap.

## 5. Scope honesty — HOLDING, one strain

`scope.not` is validator-required and feeds the ranking's scope gate. Strain observed: `env-config` carries 6 gotchas and a long `scope.not` — the field is load-bearing.
**Threshold:** scope bloat → substructure the field (nested applies/not lists), *not* a facets migration.

## 6. No curatorial hot path — HOLDING

Zero manual triage in the gate. The nightly timer (03:30, Persistent) runs gate + `check_deltas` + site rebuild unattended; decay is automatic via stale-review reporting. No curator exists or is planned.

## 7. Context budget — WATCH (concrete number)

`env-config`'s summary sits at **277 of 280 characters** — one more clause forces truncation discipline or a summary split. The next manifest edit is the first real test of the budget as adoption criterion.

## Ladder strain

None observed: 8 packages, tiers 1–4 live, tiers 0 and 5 unused (5 cite-only). Facets migration stays deferred until the ladder strains.

## AnTT probe (2026-12-19)

- `antt-core` exists in-tree: a checker with no elaborator, proved kernel re-checks theorems from an empty kernel.
- **No release binary** — build from source (Cargo bootstrap, x86-64 Linux); community `rattle-doctor` is a readiness checker, not a proof checker.
- Issue #62 (AnTT agent toolkit: MCP server, CI action, proof benchmark) open as of today.

**Verdict:** tier 5 stays cite-only (D6). Trigger to build: a package actually needs machine-checking, or #62 lands a usable toolkit. Not before.

**Update 2026-12-20:** trigger partially fired. No release asset exists in
anthropics/rattle, but the toolkit is usable: `skills/antt/SKILL.md` vendored
(Apache-2.0), the checker builds from source (`cargo build --release` in the
antt folder; binary at `~/src/rattle/antt/target/release/antt`), and
the `antt` job in the `gate` workflow builds it in CI (a separate `proofs.yml` registration proved unrepairable — stale trigger set, zero jobs on every push; folded into the proven-alive gate registration instead).
First machine-checked artifact: `proofs/antt/src/Order.antt` — the order laws
on version triples, the model behind semver's `compare` (manifest contract
c4). Gate stage 5 runs `antt check` when the binary is present and says SKIP
honestly when it is not.

## Consumer pattern

Two vendored consumers now (spotter: retry-backoff + lru-ttl-cache; civ6codex: env-config), each with a consumer-workload review replayed as first-class evidence. `check_deltas` green across both. The vendoring pattern generalizes past its first instance.