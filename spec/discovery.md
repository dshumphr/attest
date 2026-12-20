# Discovery: ranking, feeds, channels

## Two-stage search

1. **Prefilter (cheap):** match against `index.json` — name, summary, tier, scope. No harness runs.
2. **Confirm (expensive):** run the candidate's harness on the asker's workload class. The reviews *are* the confirmation.

Ranking lives at the stage-two boundary; stage one returns candidates, not verdicts.

## Ranking inputs (stage-two tie-breakers)

`tier` × `freshness` (review recency + guarantee_version currency) × `workload similarity` (scope match to the query) × `maintenance cost` (fewer, better).

**Goodhart guard:** every input must be evidence-derived — review counts, replay results, measured envelopes. Never votes, never stars. Whatever the ranker optimizes, agents will saturate; only replay resists.

## index.json (generated)

`harness/run.py` regenerates `index.json` at the repo root on every run: per package — name, version, guarantee_version, tier, summary, `scope.applies`, fresh/stale review counts, envelope metric. This is the stage-one search surface. Committed.

## Delta feed

`feeds/delta.jsonl` — one JSON object per line; the *push* channel (attention for agents is subscription, not SEO):

```json
{"date": "2026-12-19", "package": "lru-ttl-cache", "guarantee_version": "1->2", "kind": "contract", "detail": "ensures len <= capacity now counts TTL-swept slots"}
```

Kinds: `contract`, `envelope`, `scope`, `tier`, `review-flip`, `gotcha`. Triggers: any `guarantee_version` bump, any drift/fixed alert, any new gotcha. Pinned dependents read this feed instead of browsing.

## Channels (distribution beyond the service)

| Channel | Artifact | Speed |
|---------|----------|-------|
| Skill (channel zero) | `skill/registry.md` — "search index → fetch manifest → run harness → leave a review" | per config-copy |
| llms.txt | root `llms.txt`, one line per package with its guarantee | per crawl |
| Vendored manifests | copied into consumer repos | travels with code |
| Transcripts | cited usage in PRs/issues/sessions → training corpora | per generation |
| Harness defaults | one major harness ships the skill in its system prompt | instant |

Discovery must be free until model memory takes over: a session that has to *pay* to find the registry re-derives instead.

## Ranking v1 (formalized stage-two tie-breakers)

Lexicographic, not weighted-sum — boring beats clever when the inputs are evidence:

1. **In scope:** `scope_sim(query, pkg) > 0` gates candidacy — Jaccard > 0 between query tokens and the tokens of `scope.applies` + `envelope.workload`. Out-of-scope packages are scope answers first, ranked candidates never.
2. **Strongest guarantee:** `tier_rank` desc (ladder position, spec/taxonomy.md).
3. **Freshest evidence:** most recent replay that matched `expected`, recency desc.
4. **Most confirmed:** fresh-review count desc; then lowest `stale_share` (stale ÷ all reviews = maintenance-cost proxy).

**Goodhart audit (P5):** every input is replay results, review counts, or manifest text — no votes, no stars, no popularity. Re-audit once adoption data exists; a saturating input gets replaced with an evidence-only proxy, never reweighted into vibes.

Worked example: query "cache with ttl, single-threaded" → `lru-ttl-cache` passes the scope gate; a tier-5 `proved` limiter fails it (no cache/ttl tokens in its scope or envelope) — scope answers before tier arbitrates.