"""Typed environment-variable config parsing. Stdlib only.

    parse_env(spec, env=os.environ, *, strict=False) -> dict

spec maps config key -> (type, default), where

  type    is one of str, int, float, bool, or path. path is str-backed:
          identity coercion, no $-expansion, no existence check — it only
          makes intent explicit in the spec.
  default is either the sentinel "required" (the key must be present in
          env) or any scalar; a missing key resolves to the default,
          coerced through the declared type.

Env values are always strings. A key present in env is ALWAYS coerced —
the empty string "" is a value, not a way to be missing: "" fails int
and bool coercion even when a default exists. Missing keys resolve to
the default or raise ConfigError when "required". Every ConfigError
message names the offending key, plus the value for coercion failures.

Bool coercion is a truth corpus, not bool(str): true/1/yes/on -> True,
false/0/no/off -> False (case-insensitive, surrounding whitespace
tolerated); anything else raises. int/float likewise tolerate
surrounding whitespace (Python's own int()/float() semantics); str and
path values are kept exactly.

With strict=True, env keys not named in the spec raise ConfigError
instead of being ignored.
"""
import os

_TRUE = frozenset(("true", "1", "yes", "on"))
_FALSE = frozenset(("false", "0", "no", "off"))

REQUIRED = "required"  # the default-sentinel string for missing-must-raise keys


class _PathType:
    """Sentinel for the `path` type: str-backed, filesystem intent."""
    __slots__ = ()

    def __repr__(self):
        return "path"


path = _PathType()


class ConfigError(ValueError):
    """Raised for a missing required key, a failed coercion, or — in
    strict mode — an env key the spec does not name. Always names the key."""


def _coerce(t, key, value):
    """Coerce value (an env string, or a default scalar) through type t."""
    if t is str or t is path:
        return value if isinstance(value, str) else str(value)
    if t is int:
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ConfigError(f"{key}={value!r}: not an int") from None
    if t is float:
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ConfigError(f"{key}={value!r}: not a float") from None
    if t is bool:
        if isinstance(value, bool):  # already-coerced default: take it
            return value
        s = str(value).strip().lower()
        if s in _TRUE:
            return True
        if s in _FALSE:
            return False
        raise ConfigError(
            f"{key}={value!r}: not a bool "
            "(true/1/yes/on or false/0/no/off, case-insensitive)")
    raise ConfigError(f"{key}: unknown type {t!r}")


def parse_env(spec, env=os.environ, *, strict=False):
    """Parse env into typed values per spec. Returns a dict with exactly
    the spec's keys. Raises ConfigError (naming the key) on a missing
    required key or a failed coercion; in strict mode also on env keys
    the spec does not name."""
    out = {}
    for key, entry in spec.items():
        t, default = entry
        if key in env:
            out[key] = _coerce(t, key, env[key])
        elif default == REQUIRED:
            raise ConfigError(f"missing required key: {key}")
        else:
            out[key] = _coerce(t, key, default)
    if strict:
        for key in env:
            if key not in spec:
                raise ConfigError(f"unknown env key: {key}")
    return out
