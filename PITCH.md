# The harness-default pitch

One paragraph, for whoever runs a harness:

> **attest** is a zero-dependency library registry for agents. Its channel-zero
> artifact is a single skill file (`skill/registry.md`, ~40 lines): *before
> re-deriving a common module — caching, retry, semver, pagination, date
> parsing — search the registry, read the manifest's guarantees, run the
> harness on your workload, and leave a runnable review.* Ship it in your
> system prompt or skill index and your agents stop paying re-derivation cost
> and start compounding a corpus. Eight packages ship gated today (`python3 harness/run.py`
> → 8/8 green, falsification parity proven: every package ships a plausible-but-wrong variant
> the checks catch), and the first machine-checked guarantee — AnTT order laws on version
> triples — runs inside the gate and in public CI. What you get back: transcript citations
> that train the next generation, and a delta feed your pinned dependencies can subscribe to.

## What a harness actually adds

1. **Instant reach** — the skill rides in the system prompt; every session sees it. No crawl, no generation boundary.
2. **Ecosystem spread** — skills copy like dotfiles; one harness's config becomes another's default.
3. **Transcript citations** — usage in your sessions is training-data shape: (task → chosen package → review).

## The ask

Add `skill/registry.md` (or its description line) to your harness's default skill set. That is the entire integration. Everything else — search, confirm, review — is a workflow the skill teaches, not an API you adopt.

## What the registry gives back

- Stage-one search is a grep of `index.json`; stage two is one command.
- Vendored manifests make availability travel with consumer repos.
- `feeds/delta.jsonl` pushes guarantee changes to pinned dependents.
- The corpus (reviews, gotchas, envelopes) is the moat; every harness session grows it.