#!/usr/bin/env python3
"""Corpus producer: scan ALL omp sessions and roll the registry up into a feed.

The registry's first real imports, from tooling that scans every omp session
instead of one project:

  - lru-ttl-cache     per-session parsed tier stats, keyed by session-entry
                      path+mtime (capacity 64, TTL 1d) — repeated runs within
                      a day reuse parses instead of re-streaming transcripts.
  - cursor-pagination stream long transcript files page-wise (page_size 512)
                      through a cursor-fetch closure over line chunks, so
                      marker counting stays memory-bounded.
  - measure_adoption  the tier regexes and session granularity: one session
                      = one top-level entry under ~/.omp/agent/sessions,
                      tiered MENTION / CONFIRMED / REVIEWED / RE-DERIVE /
                      other, exactly as tools/measure_adoption.py does.

Modes:
  (default)    print the corpus report: sessions, tier cohorts, gotcha count
               (canon/gotchas.jsonl), review count, package count.
  --snapshot   append one JSON line to feeds/corpus.jsonl: one line per run,
               deduped by date (today's line is replaced in place). Run
               nightly via tools/nightly.sh so the dashboard history grows.
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# --- registry imports, the boring way: sys.path the dir, then import ---------
sys.path.insert(0, str(ROOT / "tools"))
import measure_adoption as ma  # noqa: E402  tier regexes + session tree

sys.path.insert(0, str(ROOT / "packages" / "lru-ttl-cache"))
import impl as lru_impl  # noqa: E402  LRUCache

# Both packages ship impl.py: drop the shared module name so the second
# import resolves cursor-pagination's impl, not lru's cached one.
sys.path.pop(0)
sys.path.insert(0, str(ROOT / "packages" / "cursor-pagination"))
sys.modules.pop("impl")
import impl as pagination  # noqa: E402  paginate
sys.path.pop(0)

LRUCache = lru_impl.LRUCache
paginate = pagination.paginate

CANON_GOTCHAS = ROOT / "canon" / "gotchas.jsonl"
FEED = ROOT / "feeds" / "corpus.jsonl"
PKGS = ROOT / "packages"

PAGE_SIZE = 512              # lines per fetched chunk
CACHE_CAPACITY = 64
CACHE_TTL_MS = 86_400_000    # 1 day: intra-day re-runs reuse parses

# Snapshot tier keys, in feed order (same cohorts as measure_adoption).
TIER_ORDER = ("REVIEWED", "CONFIRMED", "MENTION", "RE-DERIVE", "other")

# Marker regexes, imported from measure_adoption — same patterns, so tiering
# agrees with `python3 tools/measure_adoption.py` by construction.
MARKERS = (
    ("MENTION", ma.MENTION),
    ("CONFIRMED", ma.CONFIRMED),
    ("REVIEWED", ma.REVIEWED),
    ("RE-DERIVE", ma.DERIVE),
)


def _chunk_fetch(path: Path):
    """Cursor-fetch closure for paginate: fetch(cursor) -> (chunk, next).

    cursor is a byte offset (None = start); each page is up to PAGE_SIZE
    lines joined into one string; end of file yields an empty page. Memory
    stays bounded by one page regardless of transcript size.
    """
    def fetch(cursor):
        offset = 0 if cursor is None else cursor
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            fh.seek(offset)
            lines = []
            for _ in range(PAGE_SIZE):
                line = fh.readline()
                if not line:
                    break
                lines.append(line)
            if not lines:
                return [], None
            return ["\n".join(lines)], fh.tell()
    return fetch


def _session_files(entry: Path) -> list[Path]:
    """Files of one session entry — same membership rule as
    measure_adoption.session_text (recursive, suffix-filtered)."""
    if entry.is_file():
        return [entry]
    return [f for f in entry.rglob("*")
            if f.is_file() and f.suffix in ("", ".json", ".jsonl", ".txt", ".log")]


def parse_entry(entry: Path) -> dict:
    """Stream one session's files page-wise; count marker hits; tier it.

    Tier precedence is measure_adoption.tier_of verbatim (REVIEWED beats
    CONFIRMED beats MENTION; failing all three, RE-DERIVE on derive-code
    markers; else other). Returns {"tier", "files", "bytes"} — the parsed
    per-session stats the LRU cache holds.
    """
    hits = {name: 0 for name, _ in MARKERS}
    files = _session_files(entry)
    nbytes = 0
    for f in files:
        try:
            nbytes += f.stat().st_size
            for chunk in paginate(_chunk_fetch(f), PAGE_SIZE):
                for name, rx in MARKERS:
                    hits[name] += len(rx.findall(chunk))
        except OSError:
            pass               # unreadable file: measure_adoption skips it too
    tier = "MENTION" if hits["MENTION"] else ""
    if hits["CONFIRMED"]:
        tier = "CONFIRMED"
    if hits["REVIEWED"]:
        tier = "REVIEWED"
    if not tier:
        tier = "RE-DERIVE" if hits["RE-DERIVE"] else "other"
    return {"tier": tier, "files": len(files), "bytes": nbytes}


# Per-session parsed tier stats: key = (entry path, mtime_ns), value = stats.
# The mtime in the key invalidates on change; the 1-day TTL bounds staleness;
# capacity 64 bounds memory. Within a process (e.g. a dashboard consumer
# calling collect() repeatedly), repeated runs in a day reuse parses.
_stats_cache = LRUCache(capacity=CACHE_CAPACITY, ttl_ms=CACHE_TTL_MS)
_cache_hits = 0
_cache_misses = 0


def session_stats(entry: Path) -> dict:
    global _cache_hits, _cache_misses
    try:
        key = (str(entry), entry.stat().st_mtime_ns)
    except OSError:
        key = (str(entry), 0)
    stats = _stats_cache.get(key)
    if stats is not None:
        _cache_hits += 1
        return stats
    _cache_misses += 1
    stats = parse_entry(entry)
    _stats_cache.put(key, stats)
    return stats


def _count_jsonl(path: Path) -> int:
    if not path.is_file():
        return 0
    return sum(1 for ln in path.read_text().splitlines() if ln.strip())


def _registry_counts() -> tuple[int, int]:
    """(review lines across all packages, package count), manifest-driven."""
    reviews = packages = 0
    for p in sorted(PKGS.iterdir()):
        mpath = p / "manifest.json"
        if not mpath.is_file():
            continue
        packages += 1
        reviews += _count_jsonl(p / str(json.loads(mpath.read_text())
                                        .get("reviews", "reviews.jsonl")))
    return reviews, packages


def collect() -> dict:
    """Scan all sessions + registry counts. Read-only over the tree."""
    entries = sorted(e for e in ma.SESS.iterdir() if not e.name.startswith("."))
    cohorts = {name: [] for name in TIER_ORDER}
    for e in entries:
        cohorts[session_stats(e)["tier"]].append(e.name)
    reviews, packages = _registry_counts()
    return {
        "entries": entries,
        "cohorts": cohorts,
        "gotchas": _count_jsonl(CANON_GOTCHAS),
        "reviews": reviews,
        "packages": packages,
        "cache_hits": _cache_hits,
        "cache_misses": _cache_misses,
    }


def report(data: dict) -> None:
    print(f"corpus: {len(data['entries'])} sessions under {ma.SESS}")
    for name in TIER_ORDER:
        members = data["cohorts"][name]
        if members:
            print(f"{name:<10} {len(members):>3}  {', '.join(members)}")
        else:
            print(f"{name:<10} {len(members):>3}")
    deep = len(data["cohorts"]["REVIEWED"]) + len(data["cohorts"]["CONFIRMED"])
    denom = deep + len(data["cohorts"]["RE-DERIVE"])
    if denom:
        print(f"adoption rate (confirm+ / confirm+ + re-derive): "
              f"{deep}/{denom} = {deep / denom:.0%}")
    print(f"gotchas:   {data['gotchas']:>3}  (canon/gotchas.jsonl)")
    print(f"reviews:   {data['reviews']:>3}  across packages")
    print(f"packages:  {data['packages']:>3}")
    print(f"parse cache: {data['cache_hits']} hits / {data['cache_misses']} "
          f"misses (lru-ttl-cache capacity {CACHE_CAPACITY}, ttl 1d)")


def snapshot(data: dict) -> dict:
    """The feeds/corpus.jsonl line for this run (key order per feed spec)."""
    return {
        "date": date.today().isoformat(),
        "sessions": len(data["entries"]),
        "tiers": {name: len(data["cohorts"][name]) for name in TIER_ORDER},
        "gotchas": data["gotchas"],
        "reviews": data["reviews"],
        "packages": data["packages"],
    }


def write_snapshot(line: dict) -> str:
    """One line per run, deduped by date: today's line replaces in place,
    any earlier line for the same date drops; other lines stay untouched."""
    today = line["date"]
    fresh = json.dumps(line)
    out: list[str] = []
    replaced = False
    if FEED.is_file():
        for ln in FEED.read_text().splitlines():
            if not ln.strip():
                continue
            try:
                same_date = json.loads(ln).get("date") == today
            except json.JSONDecodeError:
                same_date = False
            if same_date:
                if not replaced:
                    out.append(fresh)
                    replaced = True
            else:
                out.append(ln)
    if not replaced:
        out.append(fresh)
    FEED.parent.mkdir(parents=True, exist_ok=True)
    FEED.write_text("\n".join(out) + "\n")
    return "refreshed" if replaced else "appended"


def main() -> int:
    if not ma.SESS.is_dir():
        print(f"no sessions dir: {ma.SESS}", file=sys.stderr)
        return 1
    data = collect()
    if "--snapshot" in sys.argv[1:]:
        line = snapshot(data)
        how = write_snapshot(line)
        print(f"corpus snapshot {how}: {FEED.relative_to(ROOT)}")
        print(json.dumps(line))
        return 0
    report(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())