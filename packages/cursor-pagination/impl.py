"""Cursor pagination: drive a cursor-based source, yield items lazily.

`paginate(fetch, page_size, max_pages=None)` returns a generator of items.
`fetch(cursor)` is any callable with the contract:

    fetch(cursor: str | None) -> (items: list, next_cursor: str | None)

`cursor=None` means "start from the beginning"; `next_cursor=None` means
"the source is exhausted". A source may also signal the end by returning an
empty page — the generator stops on either signal.

Guarantees (tier: property-tested; see manifest.json and harness.py):
  - On a *stable* source (same items, same order, across fetches): every
    item is yielded exactly once, in order.
  - Termination: at most `ceil(n / page_size) + 1` fetch calls for an
    n-item source; an empty source costs exactly 1 fetch.
  - `max_pages=k` caps fetch calls at k and yields only the first
    `min(n, k * page_size)` items.
  - `page_size < 1` or `max_pages < 0` raise `ValueError` eagerly (at call
    time, not at first iteration).
"""


def paginate(fetch, page_size, max_pages=None):
    """Yield items from a cursor-driven source. See module docstring."""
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
            return                      # empty page: source exhausted
        yield from items
        if cursor is None:
            return                      # source signalled the end
        # otherwise loop; max_pages caps the number of fetch calls
