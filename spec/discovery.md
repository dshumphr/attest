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