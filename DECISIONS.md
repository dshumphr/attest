# Decision ledger

Tracking rule: **taste budget goes to irreversible decisions**; everything reversible gets agent autonomy plus automated checks. Review cadence happens at format boundaries only.

| ID | Decision | Reversibility | Status | Rationale / alternatives |
|----|----------|---------------|--------|--------------------------|
| D1 | Name: `attest` | Hard (memory token) | **stamped** | Evidence/attestation matches the moat. Alt: `warrant`, `keel`, `proveance` |
| D2 | Manifest = JSON with this field set | Irreversible (lingua franca) | **stamped** | JSON is machine-legible everywhere; fields = claims + evidence + scope |
| D3 | Guarantee ladder, tiers 0–5 | Irreversible (defines "proven") | **stamped** | Ladder chosen over orthogonal facets for PoC; facets are the serious alternative |
| D4 | Review = runnable JSONL record | Irreversible | **stamped** | Double-duty: feedback and contribution (opinion + test) |
| D5 | Contract text in AnTT-compatible syntax | Semi-irreversible | **stamped** | Converge with Rattle instead of competing; tier-5 packages slot in untranslated |
| D6 | Tier 5 (`proved`) is cite-only in PoC | Reversible | **stamped** | AnTT checker not landed (watched 2026-12-19; deferral explicit); honesty over theater |
| D7 | Two-stage ranking (index prefilter → harness confirm) | Reversible | **stamped** | Cheap prefilter, expensive confirm; evidence-based inputs only (Goodhart guard) |
| D8 | Seed portfolio: semver, lru-ttl-cache, retry-backoff, cursor-pagination, date-duration-parse | Reversible | **stamped** | High re-derivation frequency; tiers span the ladder. Next wave green-lit 2026-12-19: rate-limiter, env-config, error-aggregation |
| D9 | Tooling = Python 3 stdlib only | Reversible | **stamped** | Boring, universal, zero deps. Alt: Node/Bun single-file |
| D10 | Workload sketches: shape, not content | Reversible (format rule) | **stamped** | Privacy: the review corpus carries no user data |

> Stamped 2026-12-19 by danh (plan approval). Reversible rows stay reversible; re-stamp at format boundaries only.

> 2026-12-20 update: D6's build trigger partially fired. The AnTT toolkit is usable (vendored skill, source build, CI job), so semver now carries contract **c4** — the order laws machine-checked in `proofs/antt/src/Order.antt` — while c2 (the implementation-level total-order claim) stays cite-only per D6. Tier stays `contracted`: the proof is of the model, not of the Python.