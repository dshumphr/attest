"""Broken variant: bool via Python's bool(str).

Everything matches the real impl except the bool branch, which uses the
classic trap — `bool(value)` on the raw string. bool("false") is True
because every non-empty string is truthy, so "false", "0", "off" and
"" all come back True, and "maybe" is accepted instead of raising.
Introspection looks fine; the truth table is wrong for every string
that means "no".
"""
import os

_TRUE = frozenset(("true", "1", "yes", "on"))
_FALSE = frozenset(("false", "0", "no", "off"))

REQUIRED = "required"


class _PathType:
    __slots__ = ()

    def __repr__(self):
        return "path"


path = _PathType()


class ConfigError(ValueError):
    """Raised for a missing required key, a failed coercion, or — in
    strict mode — an env key the spec does not name. Always names the key."""


def _coerce(t, key, value):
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
        if isinstance(value, bool):
            return value
        # The trap: bool("false") is True — non-empty strings are truthy.
        return bool(str(value))
    raise ConfigError(f"{key}: unknown type {t!r}")


def parse_env(spec, env=os.environ, *, strict=False):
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
