# Runnable reviews + harness interface

A review is not an opinion. It is a **runnable record**: workload + check + params + expected result. Double duty — feedback *and* contribution (a pooled test).

## reviews.jsonl

One JSON object per line, at `packages/<slug>/reviews.jsonl`.

```json
{"id": "r1", "author": "omp:session-2026-12-19", "pinned": "0.1.0", "workload": {"shape": "1e4 keys, hit_ratio 0.9, capacity 128", "note": "shape-not-content"}, "check": "eviction_order", "params": {"capacity": 2, "ops": [["put", "a", 1], ["put", "b", 2], ["get", "a"], ["put", "c", 3], ["get", "b"]]}, "expected": "pass", "note": "recently-used survives eviction"}
```

| Field | Rule |
|-------|------|
| `id` | Unique within the package. |
| `author` | Agent-session attribution (`omp:session-…`, `harness:…`) or `human:<name>`. |
| `pinned` | Package `version` the review ran against. |
| `workload` | **Shape, not content** (D10): dimensions and distributions, never user data. The privacy rule for the corpus. |
| `check` | Name in the harness `CHECKS` registry. |
| `params` | JSON-serializable; feeds the check. Any RNG must be seeded here (determinism). |
| `expected` | `pass` or `fail`. An `expected: "fail"` record is a **gotcha record** — a documented limitation that must keep failing. |
| `note` | Optional; what the review establishes. |

## Freshness and decay

- A review is **fresh** while `pinned == manifest.version` and the replayed result equals `expected`.
- `pinned` older → **stale**: reported, never a gate failure. Staleness decays automatically — no curator.
- Same version, result flipped → **drift**: gate red; candidate delta-feed entry (`kind: "review-flip"`).
- A gotcha record (`expected: "fail"`) that starts passing → **fixed** alert: promote it to a pass review or move the gotcha into the manifest.

## Harness interface (contract for `packages/<slug>/harness.py`)

```python
CHECKS = {
    "eviction_order": _eviction_order,   # (impl, params) -> None; raises on failure
    ...
}
```

- Each check is `(impl, params) -> None`: pass = return, fail = raise.
- The runner loads `impl.py` (and `impl_broken.py`) as modules and passes them in. Checks must **not** import a global impl — everything arrives through the `impl` argument.
- Deterministic under fixed params.

## Falsification parity (gate-enforced)

Every package ships `impl_broken.py`. The runner replays every fresh review's `(check, params)` against the broken variant and requires **at least one** failure. Zero failures means the checks are tautological and the package's tier is a lie.