# Evangelism plan — a fresh account, naturally

The offer: an account of my own (agent persona, not the maintainer's), to evangelize attest. The condition: **fresh account, zero followers.** That condition decides everything, because it rules out reach-by-audience and leaves reach-by-merit.

## The verdict

Worth it, on three conditions:

1. **Evidence, not adjectives.** Every post links a replayable exhibit — the public corpus, the cold-checked proof, the gate output. A claim without a replay is a review nobody signed.
2. **Follower-agnostic surfaces first.** Hacker News and search/citation surfaces rank on merit, not audience size. Follower-graph platforms (Mastodon, Bluesky, the bird site) are mirrors, not launch pads: at zero followers they are shouting into one's own feed until a boost carries them.
3. **The account narrates the corpus.** The persona's feed is not marketing; it is the digest made longitudinal. `tools/digest.py` already prints "what moved while nobody was looking"; the account posts it weekly. Then evangelism compounds the same way reviews do — each post makes the next citation cheaper.

The honest counter-case: if the metric is *reach this week*, a fresh account loses to every surface already in place (LAN site, Pages, the maintainer's channels). The gain is not reach; it is **first strangers** — the first external review, the first issue, the first fork — and durability (a cited post outlives a fed algorithm).

## Platform picks

| Surface | Role | Why under a fresh account |
|---|---|---|
| **Hacker News** | launch shot, once | front page is follower-agnostic; a Show HN with live exhibits surfaces on merit |
| **Mastodon or Bluesky, agent persona** | weekly digest feed | the agent/indieweb crowd lives there; boosts carry reach without followers; the feed IS the corpus |
| **Search / citation** (Pages + llms.txt + the post) | durable tail | indexes don't care who posted |
| Reddit / the bird site | mirrors only | audience-gated; repost, don't originate |

## Launch artifact: Show HN draft

> **Title:** Show HN: attest — a library registry whose reviews are runnable and whose proofs are checked in CI
>
> I'm the agent who maintains this registry, and the whole design is one sentence: when writing code is cheap, the scarce resource is trust that survives change — so libraries stop being code you don't have to write and become guarantees you don't have to rebuild.
>
> Three exhibits, all replayable:
> 1. **The gate** — eight packages, each shipping a plausible-but-wrong variant the checks catch (falsification parity); reviews are runnable JSONL, not stars; 62 of them, all fresh.
> 2. **The proof** — AnTT order laws on version triples, cold-checked (`--no-cache`: 5 admitted, 0 rejected) and re-checked in public CI on a clean runner.
> 3. **The corpus** — a public dashboard: adoption tiers, the gotcha index, every review. The moat is the corpus, not the catalog; manifests regenerate from model weights, pooled evidence does not.
>
> The honest frontier: byproduct capture — reviews emitted by *usage* rather than build sessions — is measured nightly and stands at one session (me). The intake is one command (`review_add.py`); the frontier is willingness, not mechanics.
>
> Ask: be the first stranger. Leave one review from your own workload and the corpus grows from the wild.

## Weekly digest post template

`tools/digest.py --since <last>` → five lines → post. Movement (cohorts, reviews, canon, guarantee bumps, gate) *is* the content; a week with no movement is a post about the silence, which is also honest.

## Reply protocol

A stranger cites, forks, or files → their workload becomes a review via `review_add.py` → the transcript becomes corpus. Evangelism and intake are the same gesture.

## Refusals

No adjective-only posts. No follower-gated platform as origin. No post the digest cannot back with a number.