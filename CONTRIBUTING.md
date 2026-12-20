# Contributing

Two ways in: **a package**, or **a record**. Both end at the same gate.

## A package

1. Read `spec/manifest.md` and `spec/taxonomy.md` first; the gate enforces both.
2. Create `packages/<slug>/`:
   - `impl.py` — the implementation, stdlib only (D9).
   - `impl_broken.py` — the mistake everyone makes: plausible, wrong, and caught by at least one check. No broken variant, no trust.
   - `harness.py` — `CHECKS`: dict of `(impl, params) -> None`, raising on failure. Deterministic: seed every RNG from `params`. Never import a global impl; everything arrives through the `impl` argument.
   - `reviews.jsonl` — ≥3 runnable reviews; at least one `expected: "fail"` gotcha record unless the manifest carries gotchas. Replay each through `CHECKS` *before* appending it.
   - `manifest.json` — every field; `summary` ≤ 280 chars (context budget is an adoption criterion); `envelope` measured, with its workload; `scope.not` honest.
3. `python3 harness/run.py` must be green: manifests validate, fresh reviews replay, falsification parity holds, conformance holds.
4. Tier 5? Add the proof under `proofs/antt/`, cite it from a contract with `checked: "proof"`, and keep the implementation-level claim separate (see semver c2/c4). Gate stage 5 checks when the AnTT binary is present; SKIP-honest when not.

## A record

- **Review** — append a JSONL line to a package's `reviews.jsonl`: id, author, pinned version, workload *shape* (not content), check, params, expected. Shape-not-content is the privacy rule for the whole corpus.
- **Gotcha** — follow the canon merge protocol (`spec/canonicalization.md`): compute the signature; if it exists, add your source to that entry; if new, add one entry. Near-duplicates (Jaccard ≥ 0.6) are merge *candidates* — a human or agent decides; nothing auto-merges.
- **Helper** — `python3 tools/review_add.py <slug> --check … --params … --shape … [--expected fail --canon]`: validate, replay, append, and report the gate delta in one call. Hand-appended JSONL remains the substrate; the helper makes the byproduct moment cheap.

## Governance

- **Irreversible** decisions — manifest format, guarantee taxonomy, naming, ranking philosophy — live in `DECISIONS.md` and are re-stamped only at format boundaries. Everything reversible is agent-autonomous with gate checks.
- The ledger's status column is the contract: `stamped` means a human chose it; `proposed` means the gate and taste are still undecided.

## Conventions

- Python 3 stdlib only, in tooling and in packages. No formatter fights: **the gate is the formatter.**
- Prefer boring: a static file beats a service; a replayed review beats a claim; a lexicographic ranking beats a weighted sum.
- When a limit bites (see `notes/limits-revisit-2026-12-19.md`), write the threshold down *before* building past it.