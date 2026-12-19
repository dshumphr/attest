"""Broken variant: page-boundary off-by-one (prefetch that forgets to yield).

Same API and same validation as `impl.py`, but after a *full* page it
eagerly prefetches the next page "to stay ahead" — then yields the current
page and continues from the prefetched cursor. The prefetched items are
never yielded: at every full-page boundary one page of items is skipped.
Duplicating variant is the mirror image; skipping is what this one does.

Fails completeness_no_dupes / exact_multiple_pages / termination_bound /
max_pages_respected on the reviews' params; passes empty_source and
rejects_invalid_args (the bug lives strictly in the page loop).
"""


def paginate(fetch, page_size, max_pages=None):
    """Yield items from a cursor-driven source. See impl.py docstring."""
    if page_size < 1:
        raise ValueError(f"page_size must be >= 1, got {page_size!r}")
    if max_pages is not None and max_pages < 0:
        raise ValueError(f"max_pages must be None or >= 0, got {max_pages!r}")
    return _iterate(fetch, page_size, max_pages)


def _iterate(fetch, page_size, max_pages):
    cursor = None
    pages = 0
    while max_pages is None or pages < max_pages:
        items, cursor = fetch(cursor)
        pages += 1
        if not items:
            return
        yield from items
        if cursor is None:
            return
        if len(items) == page_size:
            # BUG: eager prefetch after a full page — the fetched page is
            # dropped on the floor and the cursor jumps past it, skipping
            # a whole page of items at every boundary.
            _, cursor = fetch(cursor)
            if cursor is None:
                return
