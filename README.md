# attest

A library registry built for agents, not humans.

**Thesis:** when writing code is cheap, the scarce resource is not production but *trust that survives change*. Libraries stop being "code you don't have to write" and become "guarantees you don't have to rebuild." `attest` is where those guarantees live: manifests carrying machine-checkable claims, reviews that are *runnable*, and evidence that compounds with every use.

**Moat:** the corpus, not the catalog. Manifests and summaries regenerate from model weights; pooled reviews, gotchas, measured envelopes, and freshness history do not. Everything here over-invests in evidence.

## Layout

| Path | What |
|---|---|
| `spec/manifest.md` | The manifest format — lingua franca (irreversible artifact) |
| `spec/taxonomy.md` | Guarantee tiers 0–5 and their falsification rules |
| `spec/review.md` | Runnable review format + harness interface |
| `spec/discovery.md` | Two-stage search, ranking, delta feeds, channels |
| `DECISIONS.md` | Reversibility ledger — where human taste belongs |
| `harness/run.py` | The gate: validates manifests, replays reviews, proves falsification parity |
| `packages/<slug>/` | Seed packages: impl, broken variant, harness, reviews, manifest |
| `demos/` | Contrast demos (re-derivation vs registry) |
| `skill/` | Channel-zero skill file |
| `llms.txt` | Agent-legible entry point |
| `feeds/delta.jsonl` | Push channel for pinned dependents |

## The gate

```
python3 harness/run.py                # all packages
python3 harness/run.py --only lru-ttl-cache
```

Green means: every manifest validates against `spec/manifest.md`, every fresh review replays to its recorded result, and every package's broken variant fails at least one check (**falsification parity** — a harness that cannot go red is a harness nobody can trust). The runner also regenerates `index.json`, the stage-one search surface.

## Status

PoC built and gated: five seed packages — `semver`, `lru-ttl-cache`, `retry-backoff`, `cursor-pagination`, `date-duration-parse` — 35 fresh reviews, gate **5/5 green** with falsification parity proven (every broken variant goes red). Seeds selected by re-derivation frequency; tiers span `tested` → `contracted`. Distribution artifacts live: `llms.txt`, `skill/registry.md`, `feeds/delta.jsonl`, `demos/contrast-lru.md`. See `DECISIONS.md` — D1–D10 proposed, awaiting stamp.

Review site: **http://10.0.0.180:8092/** — served by `attest-site.service` (archdesk, :8092); regenerate with `python3 tools/build_site.py`.