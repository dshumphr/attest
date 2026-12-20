# Changelog

## Unreleased

- `tools/review_add.py` — the review-intake tooth: validate shape, replay against the harness, append, report the gate delta; refuses a review that does not replay; `--canon` routes gotcha reviews through the canon merge protocol.
- First reviews received through it: retry-backoff r9 (call bound) and r10 (gotcha record, canon-routed).

## v0.1.0 — 2026-12-20

Launch. First tagged release: a stranger can clone, trust, use, and browse without the maintainer in the loop.

### Added

- **Eight attested packages** — `semver`, `lru-ttl-cache`, `retry-backoff`, `cursor-pagination`, `date-duration-parse`, `rate-limiter`, `env-config`, `error-aggregation`. Gate 8/8 with falsification parity (every package ships a plausible-but-wrong variant the checks catch) and conformance (deterministic double-run, orphan-check coverage, gotcha signal per package).
- **Runnable review corpus** — 60+ records, shape-not-content workloads, gotcha records that must keep failing, freshness decay. Canon gotcha index + dedupe layer (`canon/`, `tools/dedupe_canon.py`); delta feed + vendored-drift check (consumers: spotter, civ6codex).
- **Tier-5 mechanism** — AnTT order laws on version triples (`proofs/antt/src/Order.antt`, cold-checked: 5 admitted, 0 rejected, 0 holes); gate stage 5 runs the checker when present and says SKIP honestly when not; the `antt` CI job builds the checker from source.
- **Channels** — registry skill (installed as an omp skill; `PITCH.md`), `llms.txt`, corpus dashboard (adoption history, gotcha browser, review browser), nightly gate + corpus snapshot + rebuild timer, contrast demos ×5.
- **Public surface** — GitHub repo with CI gate matrix (Python 3.12/3.14) + antt job; GitHub Pages corpus; LICENSE (MIT, matching every manifest); `CONTRIBUTING.md`; `tools/vendor.py` one-command adoption.
- **Governance** — decision ledger D1–D10 stamped; limits-revisit memo written against real numbers; this changelog.

### Notes

- Tier-5 proofs are of the order *model*; the implementation-level total-order claim (semver c2) stays cite-only per D6. The tier stays `contracted` until a proof covers the implementation.
- Byproduct capture — reviews emitted by *usage* rather than build sessions — is the open frontier. It is measured nightly (`feeds/corpus.jsonl`), not assumed.

## Pre-tag history (2026-12-19 → 20)

- Foundation: specs (manifest / taxonomy / review / discovery), gate runner, charter, decision ledger.
- Distribution: channel-zero skill, llms.txt, delta feed, demos, LAN review site, public repo + CI.
- Corpus: producer tool with first real imports, nightly snapshots, public dashboard.
- Tier 5: vendored AnTT skill, machine-checked order laws, gate stage 5, antt CI job.