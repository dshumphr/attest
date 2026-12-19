# Manifest format (v0)

The manifest is the package's *trust artifact*: claims, evidence, scope. It is what an agent reads to decide whether to use a package without reading the package.

## Canonical name

- Lowercase hyphenated ASCII slug: `lru-ttl-cache`, not `LRUTTLCache`.
- Globally unique within the registry. One name, one spelling, everywhere — memory tokens only work if consistent.
- **Dedupe convention:** before adding an entry, search `index.json` for near-duplicates. Reviews and gotchas attach to *existing* entries instead of free text. Redundancy is the registry's natural enemy.

## manifest.json

One per package, at `packages/<slug>/manifest.json`. All fields required unless noted.

```json
{
  "name": "lru-ttl-cache",
  "version": "0.1.0",
  "guarantee_version": 1,
  "tier": "property-tested",
  "summary": "Bounded LRU cache with TTL eviction. Single-threaded, in-process. len(cache) <= capacity always holds.",
  "language": "python",
  "entry": "impl.py",
  "contracts": [
    {"id": "c1", "kind": "requires", "text": "capacity >= 1 and ttl_ms >= 0", "checked": "harness"},
    {"id": "c2", "kind": "ensures", "text": "len(cache) <= capacity at all times", "checked": "harness"}
  ],
  "envelope": {
    "metric": "get p50 (warm)",
    "value": "~1 us",
    "workload": "1e4 keys, 90/10 hit/miss, capacity 128",
    "measured_on": "archdesk, CPython 3.14",
    "date": "2026-12-19"
  },
  "scope": {
    "applies": "single-threaded in-process use; hashable keys; ttl_ms=0 disables expiry",
    "not": "distributed; persistence; concurrent writers; clock rollback"
  },
  "gotchas": [
    "TTL eviction is lazy: expired entries stay unreadable but may occupy slots until touched"
  ],
  "harness": "harness.py",
  "reviews": "reviews.jsonl",
  "announced": "2026-12-19",
  "maintainer": "danh+omp",
  "license": "MIT"
}
```

### Field notes

| Field | Rule |
|-------|------|
| `name` | Canonical slug, above. |
| `version` | Semver `X.Y.Z` of the *implementation*. |
| `guarantee_version` | Integer ≥ 1. Bumped when any contract, envelope, scope, or tier changes — even if `version` does not. This is the delta-feed key: dependents subscribe to guarantee changes, not just code changes. |
| `tier` | One of `spec/taxonomy.md`. A floor, not a ceiling. |
| `summary` | ≤ 280 chars. Context budget is an adoption criterion: a manifest that costs more context than it saves is a net loss. |
| `contracts` | `requires`/`ensures` in AnTT-compatible syntax. `checked` ∈ {`harness`, `proof`, `none`}; a `none` claim is allowed but must say why in `text`. |
| `envelope` | A perf claim without its workload is a lie by omission: all five subfields required. |
| `scope` | The validity envelope. Out-of-scope trust must be *detectable* from this field alone. |
| `gotchas` | Negative knowledge. Expensive to rediscover, cheap to record. |
| `entry` / `harness` / `reviews` | Paths relative to the package dir; files must exist. |

## Guarantee versioning

`guarantee_version` is independent of `version`:

- Code fix, same behavior → bump `version` only.
- Contract weakened or strengthened, envelope shifted materially, scope narrowed, tier changed → bump `guarantee_version` **and** emit a delta-feed entry (`spec/discovery.md`).

## Vendoring (the distribution unit)

Manifests travel with consumers: copy `packages/<slug>/manifest.json` into your repo, lockfile-style. Availability then survives without the registry. The unit of distribution is the *vendored manifest*, not the service.