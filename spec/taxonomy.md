# Guarantee taxonomy

Tiers form a **ladder**: a package at tier N carries everything tier N−1 requires, plus more. The manifest's `tier` is a *floor* — individual claims may be stronger.

| # | Tier | Requires | Falsification (how it goes red) |
|---|------|----------|---------------------------------|
| 0 | `observed` | a summary; someone has used it | — (no claims beyond the summary) |
| 1 | `tested` | example-based suite, shipped and run in the harness | any example breaks |
| 2 | `property-tested` | invariant checks over seeded random inputs | a property counterexample appears |
| 3 | `fuzzed` | property-tested + boundary/random exploration, draw count recorded in reviews | a draw finds a violation |
| 4 | `contracted` | `requires`/`ensures` stated *and* mechanically checked at boundaries by the harness | a contract check fails |
| 5 | `proved` | machine-checked proof artifact (AnTT/Rattle) cited via `checked: "proof"` | proof artifact goes stale or the checker rejects it |

## Rules

1. **Every claim cites a check or a proof.** Uncited claims live in `summary` or `gotchas`, never as guarantees.
2. **Falsification parity.** Each package ships `impl_broken.py` — a plausible-but-wrong variant that fails at least one harness check the real impl passes. A harness that cannot go red is a harness nobody can trust. The gate enforces this mechanically.
3. **Inflation is cheap to defeat.** Tier claims are rechecked on every gate run (review replay + broken-variant run). Stale or tautological checks decay automatically — no curator required.
4. **PoC honesty (D6).** Tier 5 is *cite-only*: the manifest points at a proof artifact but the runner does not re-verify it until an AnTT checker lands. Mark it `checked: "proof"` and mean it.

## AnTT compatibility (D5)

Contract text uses Rattle/AnTT `requires` / `ensures` style so Rattle-verified packages slot into tier 5 untranslated:

```
requires capacity >= 1, ttl_ms >= 0
ensures  len(cache) <= capacity
```

The registry is what you build *around* languages like Rattle, not *in* them: implementations may be any language; the proof artifact is the strict part.