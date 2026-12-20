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

Approved PoC: **8 seed packages** (`semver`, `lru-ttl-cache`, `retry-backoff`, `cursor-pagination`, `date-duration-parse`, `rate-limiter`, `env-config`, `error-aggregation`), **60 fresh reviews**, gate **8/8 green** — falsification parity *and* conformance (deterministic double-run, orphan-check coverage, gotcha signal per package) enforced by the gate. Ledger D1–D10 stamped 2026-12-19. Corpus layer live: `canon/gotchas.jsonl` + `tools/dedupe_canon.py`; vendored-consumer drift check (`tools/check_deltas.py`: spotter, civ6codex); nightly gate+corpus-snapshot+rebuild timer; five contrast demos; adoption baseline: 2/2 confirm-or-deeper sessions, 1 reviewed.

Review site: **http://10.0.0.180:8092/** — served by `attest-site.service` (archdesk, :8092); regenerate with `python3 tools/build_site.py`. The moat is browsable at [`/corpus.html`](http://10.0.0.180:8092/corpus.html): adoption history (`feeds/corpus.jsonl`, snapshotted nightly by `tools/corpus.py`), the canon gotcha index, and every review across packages.

Public: **https://github.com/dshumphr/attest** — the corpus's citation surface; transcripts and PRs that reference it are the training-data channel.

Public corpus (GitHub Pages): **https://dshumphr.github.io/attest/** — the same corpus, publicly browsable; the LAN site stays the live one (nightly rebuilds).

![gate](https://github.com/dshumphr/attest/actions/workflows/gate.yml/badge.svg) — public CI runs the gate on Python 3.12 and 3.14 on every push: host-independent evidence.

Tier 5 is live: `proofs/antt/src/Order.antt` machine-checks the order laws behind semver's `compare` (cold `antt check --no-cache`: 5 admitted, 0 rejected, 0 holes). Gate stage 5 runs the checker when present and says SKIP honestly when not; the `antt` job in CI's `gate.yml` builds the checker from source (no release asset exists upstream).