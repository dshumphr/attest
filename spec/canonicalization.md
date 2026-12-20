# Canonicalization (dedupe layer)

The registry's natural enemy is redundancy: agents rediscover everything, so the same gotcha gets written 500 times in 50 phrasings. The dedupe layer makes merging **sublinear** — cost per new use stays flat as the corpus grows.

## Signature

`sig(text)` = lowercased, punctuation-stripped, stopwords-dropped **sorted content-word set**. Two gotchas with equal signatures are the *same* gotcha.

## The index

`canon/gotchas.jsonl` — one JSON object per line:

```json
{"sig": "ttl expired occupies slots until touched", "text": "TTL eviction is lazy: expired entries stay unreadable but occupy their slot until touched.", "sources": ["lru-ttl-cache", "omp:session-x"]}
```

## Merge rule (the whole protocol)

1. A new gotcha (from a manifest edit, a review, or transcript mining) computes `sig`.
2. **Signature exists** → append the source to `sources` and increment its confirmation count. No new entry. This is the common case: the corpus gets *stronger* without getting *bigger*.
3. **Signature new** → append one entry.
4. Near-duplicates (Jaccard ≥ 0.6, reported by `tools/dedupe_canon.py`) are **merge candidates** — a human or agent decides; nothing auto-merges, because merging loses phrasing nuance that may matter.

## Invariants

- Merge cost is O(work on the new signature), never O(corpus size) — the sublinear-merge limit from the limits ledger.
- Manifest `gotchas` stay human-readable prose; `canon/` is the machine index over them. Manifests never link into canon; canon links to manifests by source name.
- Reviews attach to a gotcha by signature, so "what went wrong last time" is one lookup, not a search.