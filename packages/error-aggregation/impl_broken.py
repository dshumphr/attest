"""Plausible-but-wrong variant (falsification parity, spec/taxonomy rule 2).

Same public API as impl.py, three believable mistakes:
  1. the default grouping key is the MESSAGE TEXT (str(exc)), not the type
     — distinct instances sharing a message collapse into one group, and
     different types sharing a message collapse too;
  2. it DEDUPES: a later instance whose key was already seen is dropped
     entirely, so count stays 1 per group and sum(count) < n whenever any
     message repeats — completeness breaks;
  3. it REORDERS: groups are sorted alphabetically by key label instead of
     kept in first-seen order.

Expected red reviews: completeness_one_group_each (dropped duplicates),
first_seen_order (alphabetical reorder + message keys), first_instance_
retained (message keys vs type oracle), custom_grouper (prefix dedupe
drops counts), trace_retention_all (same by design).
"""


class ErrorGroup:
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
    return str(exc)  # WRONG: message text, not type(exc)


def _key_label(key):
    return key.__name__ if isinstance(key, type) else str(key)


class AggregatedErrors:
    __slots__ = ("_groups",)

    def __init__(self, groups=()):
        self._groups = list(groups)

    @staticmethod
    def from_stream(errors, grouper=None):
        keyof = _default_grouper if grouper is None else grouper
        by_key = {}
        for i, exc in enumerate(errors):
            key = keyof(exc)
            if key in by_key:
                continue  # WRONG: dedupe — later instances are dropped
            by_key[key] = ErrorGroup(key, i, exc)
        groups = sorted(by_key.values(),
                        key=lambda g: _key_label(g.key))  # WRONG: reorder
        return AggregatedErrors(groups)

    @property
    def groups(self):
        return list(self._groups)

    @property
    def total(self):
        return sum(g.count for g in self._groups)

    def to_report(self):
        return "\n".join(
            f"{g.count} \u00d7 {_key_label(g.key)}: {g.exc}"
            for g in self._groups)


def aggregate(errors, grouper=None):
    return AggregatedErrors.from_stream(errors, grouper=grouper)
