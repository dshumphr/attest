# env-config

Typed environment-variable config parsing. One `parse_env` call turns a
spec of `(type, default)` pairs into a typed config dict — or a
`ConfigError` that names the offending key. Stdlib only.

```python
from impl import ConfigError, parse_env, path

SPEC = {
    "HOST":   (str,  "localhost"),
    "PORT":   (int,  "8080"),
    "RATIO":  (float, "0.25"),
    "DEBUG":  (bool, "false"),
    "LOGFILE": (path, "/var/log/app.log"),
    "TOKEN":  (str,  "required"),
}

parse_env(SPEC, {"HOST": "db.example", "DEBUG": "ON", "TOKEN": "s3cret"})
# {'HOST': 'db.example', 'PORT': 8080, 'RATIO': 0.25, 'DEBUG': True,
#  'LOGFILE': '/var/log/app.log', 'TOKEN': 's3cret'}

parse_env(SPEC, {})                     # TOKEN missing
# ConfigError: missing required key: TOKEN
parse_env(SPEC, {"PORT": "http"})       # bad coercion
# ConfigError: PORT='http': not an int
```

Types are `str`, `int`, `float`, `bool`, and `path`. `path` is
str-backed (identity, no expansion, no existence check) — it exists to
make filesystem intent explicit in the spec.

## Guarantees (harness-checked)

- **Exact key set.** The result has exactly the spec's keys — never
  extra (unknown env keys are ignored, or raise in strict mode), never
  missing (every key resolves from env or from its default).
- **Declared types.** Values carry the declared type: `int("0042")` is
  `42`, `float(".5")` is `0.5`, `path` values pass through byte-exact.
  A failed coercion raises `ConfigError` naming key *and* value.
- **Bool is a truth corpus, not `bool(str)`.** `true/1/yes/on` → `True`,
  `false/0/no/off` → `False` (case-insensitive); anything else raises.
  The broken variant (`impl_broken.py` — `bool(value)` on the raw
  string) turns `"false"` into `True` and goes red on the corpus.
- **Empty ≠ missing.** `K=""` is a *value*: it overrides the default and
  coerces by type (`""` fails `int` and `bool`, succeeds for `str`).
  Only an absent key resolves to the default — coerced through the
  type — or raises when the default is `"required"`.
- **Errors name the key.** Every `ConfigError` message contains the
  offending key; coercion errors also carry the value. The seeded fuzz
  enforces this over random specs and envs.
- **Strict mode.** `strict=True` raises on env keys the spec does not
  name; the default `strict=False` ignores them.

All of the above are replayed by `harness.py` against `reviews.jsonl`
(6 pass reviews + 2 gotcha records); the broken variant must go red,
which is what makes the green meaningful.

## Gotchas

- **Bool strings are the classic trap.** Env values are strings, and
  `bool("false")` is `True`. Always let `parse_env` coerce through the
  truth corpus — never `bool(os.environ[...])`.
- **Empty string is a value, not missing.** `K=""` coerces `""` (and
  raises for `int`/`bool`); the default never kicks in for a key that
  is present. Use absence (key unset) to mean "use the default".
- **No interpolation.** `"$HOME/.config"` stays literal — no `$VAR`
  expansion, no nested references. Apply `os.path.expandvars` (or your
  own) at the call site if you need it.
- **No unit suffixes.** `"10MB"` and `"5s"` raise; scale by the unit at
  the call site (`int(os.environ["SIZE_MB"]) * 1024 * 1024`).
- **Whitespace is type-dependent.** `int`/`float`/`bool` tolerate
  surrounding whitespace (Python's own semantics); `str` and `path`
  keep values byte-exact, spaces included.
- **Strict mode + `os.environ` is brutal.** The default env has
  everything in it: `strict=True` raises on `PATH`, `HOME`, and
  friends. Filter the env dict first, or stay lenient.

## Envelope

Measured on archdesk, CPython 3.14.7, 2026-12-19: 50-key spec (mixed
`str`/`path`/`int`/`float`/`bool`), all 50 keys set in env, 2e3 timed
calls over 5 warmed reps, `perf_counter_ns`, per-rep medians
9.6–10.0 µs.

| Operation | p50 | p99 |
|---|---|---|
| `parse_env`, 50-variable spec | ~10 µs | ~15 µs |

Startup-scale only: this is per-process config, not a hot loop.

## Scope

**Applies:** single-process startup config from string env vars;
`str`/`int`/`float`/`bool`/`path` types; lenient or strict
unknown-key modes; defaults coerced through the declared type.

**Not:** `$VAR` interpolation; unit suffixes (`10MB`, `5s`); structured
values (JSON, lists); post-startup reloads; non-string env sources;
secret redaction.

## Files

| File | Role |
|---|---|
| `impl.py` | The implementation (entry): `ConfigError`, `parse_env`, `path`. |
| `impl_broken.py` | Falsification variant: `bool(str)` — `"false"` becomes `True`. |
| `harness.py` | The `CHECKS` registry the gate replays. |
| `reviews.jsonl` | Runnable review records (6 pass, 2 gotcha-fail). |
| `manifest.json` | The trust artifact. |
