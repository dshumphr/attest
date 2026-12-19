# Decision ledger

Tracking rule: **taste budget goes to irreversible decisions**; everything reversible gets agent autonomy plus automated checks. Review cadence happens at format boundaries only.

| ID | Decision | Reversibility | Status | Rationale / alternatives |
|----|----------|---------------|--------|--------------------------|
| D1 | Name: `attest` | Hard (memory token) | proposed | Evidence/attestation matches the moat. Alt: `warrant`, `keel`, `proveance` |
| D2 | Manifest = JSON with this field set | Irreversible (lingua franca) | proposed | JSON is machine-legible everywhere; fields = claims + evidence + scope |
| D3 | Guarantee ladder, tiers 0–5 | Irreversible (defines "proven") | proposed | Ladder chosen over orthogonal facets for PoC; facets are the serious alternative |
| D4 | Review = runnable JSONL record | Irreversible | proposed | Double-duty: feedback and contribution (opinion + test) |
| D5 | Contract text in AnTT-compatible syntax | Semi-irreversible | proposed | Converge with Rattle instead of competing; tier-5 packages slot in untranslated |
| D6 | Tier 5 (`proved`) is cite-only in PoC | Reversible | proposed | AnTT checker not landed; honesty over theater |
| D7 | Two-stage ranking (index prefilter → harness confirm) | Reversible | proposed | Cheap prefilter, expensive confirm; evidence-based inputs only (Goodhart guard) |
| D8 | Seed portfolio: semver, lru-ttl-cache, retry-backoff, cursor-pagination, date-duration-parse | Reversible | proposed | High re-derivation frequency; tiers span the ladder. Next wave: rate-limiter, env-config, error-aggregation |
| D9 | Tooling = Python 3 stdlib only | Reversible | proposed | Boring, universal, zero deps. Alt: Node/Bun single-file |
| D10 | Workload sketches: shape, not content | Reversible (format rule) | proposed | Privacy: the review corpus carries no user data |