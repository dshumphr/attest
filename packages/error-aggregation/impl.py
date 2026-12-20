"""AggregatedErrors: fold a stream of exceptions into grouped report data.

The guarantee (spec/review.md style): every error in the stream is counted
exactly once; groups partition the stream by key; groups and report lines
are in first-seen order; each group retains the FIRST instance raised for
its key (traceback included) — later instances are counted, not kept.
"""


class ErrorGroup:
    """One grouping key: how many, where it first appeared, first instance.

    Attributes:
        key:        the grouping key (a type by default; anything hashable
                    a custom grouper returns).
        count:      number of stream errors that mapped to this key.
        first_seen: 0-based position in the stream of the first error with
                    this key.
        exc:        the FIRST exception instance for this key — the only
                    instance retained; its __traceback__ survives.
    """

    __slots__ = ("key", "count", "first_seen", "exc")

    def __init__(self, key, first_seen, exc):
        self.key = key
        self.count = 1
        self.first_seen = first_seen
        self.exc = exc

    def __repr__(self):
        return (f"ErrorGroup(key={self.key!r}, count={self.count}, "
                f"first_seen={self.first_seen})")


def _default_grouper(exc):
    return type(exc)


def _key_label(key):
    """Display name for a key: bare type name for types, str otherwise."""
    return key.__name__ if isinstance(key, type) else str(key)


class AggregatedErrors:
    """Grouped view of a stream of exceptions, in first-seen order.

    Build with AggregatedErrors.from_stream(errors, grouper=None) (or the
    aggregate() convenience). Inspect .groups / .total; render with
    to_report(). The groups property (every error in exactly one group)
    holds by construction: one ErrorGroup per key, counting each error.
    """

    __slots__ = ("_groups",)

    def __init__(self, groups=()):
        self._groups = list(groups)

    @staticmethod
    def from_stream(errors, grouper=None):
        """Fold an iterable of exceptions into grouped report data.

        grouper: optional callable exc -> hashable key; default groups by
        type(exc). Consumes the iterable exactly once, left to right, so
        first-seen order and first-instance identity are well defined.
        """
        keyof = _default_grouper if grouper is None else grouper
        by_key = {}
        for i, exc in enumerate(errors):
            key = keyof(exc)
            g = by_key.get(key)
            if g is None:
                by_key[key] = ErrorGroup(key, i, exc)
            else:
                g.count += 1
        # dict preserves insertion order -> groups come out first-seen.
        return AggregatedErrors(by_key.values())

    @property
    def groups(self):
        """ErrorGroup list in first-seen order (a copy; groups are shared)."""
        return list(self._groups)

    @property
    def total(self):
        """Total number of errors counted (== len of the input stream)."""
        return sum(g.count for g in self._groups)

    def to_report(self):
        """Deterministic summary text: one '<N> × <Key>: <first message>'
        line per group, in first-seen order. Empty stream -> '' (no crash).
        """
        return "\n".join(
            f"{g.count} \u00d7 {_key_label(g.key)}: {g.exc}"
            for g in self._groups)


def aggregate(errors, grouper=None):
    """Convenience wrapper around AggregatedErrors.from_stream."""
    return AggregatedErrors.from_stream(errors, grouper=grouper)
