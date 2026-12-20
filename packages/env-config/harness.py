"""Harness checks for env-config.

Contract (spec/review.md): each check is (impl, params) -> None;
pass = return, fail = raise. No global impl import — everything arrives
via the `impl` module argument (which exposes ConfigError, path,
REQUIRED and parse_env). Deterministic under fixed params; every RNG is
seeded here.

The seeded fuzz draws specs over zero-padded keys K00..K11 (equal width,
so no key is a substring of another) crossed with env values from
per-type pools that mix coercible and non-coercible strings. Invariants:
the result's keys are exactly the spec's keys, and every ConfigError
names the spec key it concerns — plus that key's env value when the key
is present with a value that failed coercion.
"""
import random

_TYPE_NAMES = ("str", "int", "float", "bool", "path")

# Per-type value pools: some coerce, some don't, so fuzz draws hit every
# error path. Empty string is in several pools — it is a value, not a hole.
_VALUE_POOL = {
    "str": ("", "hello", "  spaced  ", "$HOME", "a,b,c"),
    "int": ("0", "42", "-7", "0042", "abc", "3.5", ""),
    "float": ("1.5", "-0.25", "1e3", "nan", "abc", ""),
    "bool": ("true", "TRUE", "False", "1", "0", "on", "off", "yes", "no",
             "maybe", ""),
    "path": ("", "/var/log/app.log", "rel/../out", "  spaced  ", "$XDG/x"),
}
_DEFAULT_POOL = {
    "str": ("", "fallback", "x"),
    "int": ("0", "8080", "-1"),
    "float": ("0.0", "1.5"),
    "bool": ("true", "false", "off"),
    "path": ("", "/tmp", "x"),
}


def _types(impl):
    """Type-name -> type-object map, built from the impl under test."""
    return {"str": str, "int": int, "float": float, "bool": bool,
            "path": impl.path}


# --- example-based checks -------------------------------------------------

def _type_coercion(impl, params):
    """[key, type_name, env_value, expected] cases; result must equal the
    expected value AND carry its exact type."""
    tmap = _types(impl)
    for key, tname, value, expect in params["cases"]:
        spec = {key: (tmap[tname], "required")}
        got = impl.parse_env(spec, {key: value})[key]
        if got != expect or type(got) is not type(expect):
            raise AssertionError(
                f"type_coercion: {tname}({value!r}) -> {got!r}"
                f" ({type(got).__name__}), want {expect!r}"
                f" ({type(expect).__name__})")


def _bool_trap_corpus(impl, params):
    """Truthy corpus -> True, falsy corpus -> False, raises corpus raises
    ConfigError. The trap this exists for: bool('false') is True."""
    for expect, corpus in ((True, params["truthy"]), (False, params["falsy"])):
        for v in corpus:
            got = impl.parse_env({"FLAG": (bool, "required")},
                                 {"FLAG": v})["FLAG"]
            if got is not expect:
                raise AssertionError(
                    f"bool({v!r}) -> {got!r}, want {expect}")
    for v in params["raises"]:
        try:
            got = impl.parse_env({"FLAG": (bool, "required")}, {"FLAG": v})
        except impl.ConfigError:
            continue
        raise AssertionError(
            f"bool({v!r}) accepted, returned {got!r}; want ConfigError")


def _required_missing_raises(impl, params):
    """[key, type_name] pairs; missing + "required" raises ConfigError
    whose message names the key."""
    tmap = _types(impl)
    for key, tname in params["keys"]:
        try:
            impl.parse_env({key: (tmap[tname], "required")}, {})
        except impl.ConfigError as exc:
            if key not in str(exc):
                raise AssertionError(
                    f"error for required {key!r} doesn't name it: {exc}")
        else:
            raise AssertionError(f"required {key!r} missing did not raise")


def _empty_vs_missing(impl, params):
    """Case dicts: {"key", "type", "default", ("env" | "missing": true),
    ("expect" | "raises": true)}. Empty string is a value — it overrides
    the default and coerces by type; missing resolves to the default."""
    tmap = _types(impl)
    for case in params["cases"]:
        key, tname, default = case["key"], case["type"], case["default"]
        spec = {key: (tmap[tname], default)}
        env = {} if case.get("missing") else {key: case["env"]}
        try:
            out = impl.parse_env(spec, env)
        except impl.ConfigError as exc:
            if not case.get("raises"):
                raise AssertionError(
                    f"{key}: unexpected ConfigError: {exc}")
            continue
        if case.get("raises"):
            raise AssertionError(
                f"{key}={case['env']!r}: want ConfigError, got {out[key]!r}")
        if key not in out:
            raise AssertionError(f"{key} absent from result {out!r}")
        got = out[key]
        expect = case["expect"]
        if got != expect or type(got) is not type(expect):
            raise AssertionError(
                f"{key}: got {got!r} ({type(got).__name__}),"
                f" want {expect!r} ({type(expect).__name__})")


def _unknown_keys_strict_mode(impl, params):
    """Lenient parse keeps exactly the spec keys with expected values and
    ignores unknown env keys; strict parse raises naming an unknown key;
    strict over a clean env equals the lenient result."""
    tmap = _types(impl)
    spec = {k: (tmap[t], d) for k, (t, d) in params["spec"].items()}
    env = dict(params["env"])
    lenient = impl.parse_env(spec, env)
    if set(lenient) != set(spec):
        raise AssertionError(
            f"lenient result keys {sorted(lenient)} != spec keys"
            f" {sorted(spec)}")
    for k, want in params["expect"].items():
        got = lenient[k]
        if got != want or type(got) is not type(want):
            raise AssertionError(
                f"lenient {k}: got {got!r} ({type(got).__name__}),"
                f" want {want!r} ({type(want).__name__})")
    unknown = [k for k in env if k not in spec]
    try:
        impl.parse_env(spec, env, strict=True)
    except impl.ConfigError as exc:
        if not any(k in str(exc) for k in unknown):
            raise AssertionError(
                f"strict error doesn't name an unknown key: {exc}")
    else:
        raise AssertionError(
            f"strict mode accepted unknown keys {unknown}")
    clean = {k: v for k, v in env.items() if k in spec}
    strict = impl.parse_env(spec, clean, strict=True)
    if strict != lenient:
        raise AssertionError(
            f"strict(clean env) {strict!r} != lenient {lenient!r}")


def _seeded_fuzz(impl, params):
    """n seeded random specs/envs. Invariants: result keys == spec keys;
    every ConfigError names the spec key it concerns, plus that key's env
    value when the failure was a coercion of a present value."""
    tmap = _types(impl)
    rng = random.Random(params["seed"])
    for trial in range(params["n"]):
        keys = rng.sample([f"K{i:02d}" for i in range(12)],
                          rng.randint(1, 6))
        spec, env = {}, {}
        for key in keys:
            tname = rng.choice(_TYPE_NAMES)
            if rng.random() < 0.4:
                default = "required"
            else:
                default = rng.choice(_DEFAULT_POOL[tname])
            spec[key] = (tmap[tname], default)
            if rng.random() < 0.8:  # else the key is absent from env
                env[key] = rng.choice(_VALUE_POOL[tname])
        for i in range(rng.randint(0, 3)):  # unknown keys: ignored, lenient
            env[f"EXTRA{i}"] = "whatever"
        try:
            out = impl.parse_env(spec, env)
        except impl.ConfigError as exc:
            msg = str(exc)
            named = [k for k in spec if k in msg]
            if not named:
                raise AssertionError(
                    f"trial {trial}: ConfigError names no spec key:"
                    f" {exc!r} (spec {sorted(spec)}, env {env})")
            for k in named:
                if k in env and repr(env[k]) not in msg:
                    raise AssertionError(
                        f"trial {trial}: error for {k!r} doesn't name its"
                        f" value {env[k]!r}: {exc!r}")
            continue
        if set(out) != set(spec):
            raise AssertionError(
                f"trial {trial}: result keys {sorted(out)} != spec keys"
                f" {sorted(spec)}")
        for k, (t, _d) in spec.items():
            v = out[k]
            if t is str or t is impl.path:
                ok = isinstance(v, str)
            elif t is int:
                ok = isinstance(v, int) and not isinstance(v, bool)
            elif t is float:
                ok = isinstance(v, float)
            else:  # bool
                ok = isinstance(v, bool)
            if not ok:
                raise AssertionError(
                    f"trial {trial}: {k} = {v!r} ({type(v).__name__}),"
                    f" want type {t!r}")


# --- gotcha checks: expected-fail reviews; the capability is missing ------

def _suffix_units(impl, params):
    """Requires unit-suffix parsing ("10MB" -> 10, "5s" -> 5). Unsupported
    by design: the suffixed value raises ConfigError, so this raises."""
    tmap = _types(impl)
    for key, tname, value, expect in params["cases"]:
        spec = {key: (tmap[tname], "required")}
        try:
            got = impl.parse_env(spec, {key: value})[key]
        except impl.ConfigError:
            raise AssertionError(
                f"GOTCHA: no unit-suffix parsing: {key}={value!r} raises;"
                f" want {expect}") from None
        if got != expect:
            raise AssertionError(
                f"{key}={value!r} -> {got!r}, want {expect}")


def _no_interpolation(impl, params):
    """Requires $VAR expansion inside values. Values are literal by
    design — "$GREETING world" stays "$GREETING world" — so this raises."""
    spec = {params["key"]: (str, "required")}
    got = impl.parse_env(spec, params["env"])[params["key"]]
    if got != params["expect"]:
        raise AssertionError(
            f"GOTCHA: no interpolation: {params['key']}={got!r},"
            f" want expanded {params['expect']!r}")


CHECKS = {
    "type_coercion": _type_coercion,
    "bool_trap_corpus": _bool_trap_corpus,
    "required_missing_raises": _required_missing_raises,
    "empty_vs_missing": _empty_vs_missing,
    "unknown_keys_strict_mode": _unknown_keys_strict_mode,
    "seeded_fuzz": _seeded_fuzz,
    "suffix_units": _suffix_units,
    "no_interpolation": _no_interpolation,
}
