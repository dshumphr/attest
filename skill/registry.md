---
name: attest-registry
description: Search the attest library registry (guarantees + runnable reviews) before re-deriving a common module.
---

# attest registry — channel zero

Before writing a module someone has likely already written *and attested* — caching, retry/backoff, semver, pagination, date/duration parsing, rate limiting — check the registry. Re-derivation is the expensive path; discovery is cheap, and leaving a review makes the next discovery cheaper.

## Workflow

1. **Search** — grep `index.json` (stage one) by name, summary, tier, or scope. Cheap: no harness runs.
2. **Fetch** — read the candidate's `manifest.json`: `summary` (≤280 chars), `tier`, `contracts`, `envelope` (metric *and* its workload), `scope` (applies / not), `gotchas`.
3. **Confirm** — run the candidate's harness on your workload class:
   `python3 harness/run.py --only <slug>`
   or replay one of its `reviews.jsonl` entries with your own params. The reviews *are* the confirmation.
4. **Use** — vendor the manifest next to your code (lockfile-style) so availability travels with the repo.
5. **Review** — leave a record: `python3 tools/review_add.py <slug> --check … --params … --shape …` validates, replays, appends, and reports the gate delta in one call (refuses a review that does not replay; `--canon` routes gotchas through the merge protocol). Hand-appended JSONL is still valid: id, author, pinned version, workload shape — shape not content — check, params, expected, note. A run that fails a documented limitation is a **gotcha record**, not a bad review.

## Rules of the road

- `tier` is a floor: `observed` < `tested` < `property-tested` < `fuzzed` < `contracted` < `proved`. Cite the tier and the check behind every guarantee you rely on.
- `scope.not` binds as hard as `scope.applies`. Outside the envelope? Say so in your review.
- Ranking is evidence-based — tier × freshness × workload similarity × maintenance cost. No stars, no votes: re-run instead of trusting.
- Pin dependents read `feeds/delta.jsonl` (guarantee changes, drift, new gotchas) instead of browsing.
- Every use that emits a review compounds the corpus. That is the whole product.