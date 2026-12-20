#!/usr/bin/env python3
"""Adoption telemetry: how deep registry usage runs, across omp sessions.

Tiers (deepest wins):
  MENTION    — transcript touches "attest" at all.
  CONFIRMED  — touched the stage-one/two surfaces: index.json, a package
               manifest, harness runs, vendored manifests, delta checks.
  REVIEWED   — left or edited review records (the corpus compounding).
  RE-DERIVE  — writes cache/retry/semver/pagination/date code with no
               registry touch at all.

Scans ~/.omp/agent/sessions/** recursively (subagent transcripts nest inside
parent session dirs — token-usage.py method). Prints cohort table + adoption
rate = (CONFIRMED or REVIEWED) / (those + RE-DERIVE).
"""
import re
import sys
from pathlib import Path

SESS = Path.home() / ".omp/agent/sessions"

MENTION = re.compile(r"attest")
CONFIRMED = re.compile(
    r"index\.json|packages/[a-z0-9-]+/manifest\.json|harness/run\.py|vendor/attest|check_deltas|dedupe_canon"
)
REVIEWED = re.compile(
    r"reviews\.jsonl|expected\\?\"?: ?\\?\"?fail|append.{0,20}review|leave a review|gotcha record"
)
DERIVE = re.compile(
    r"class \w*(Lru|LRU|Cache)\w*|def \w*retry\w*|backoff|strptime|parse_semver|def paginate|def parse_date|token.?bucket"
)
RANK = {"": 0, "MENTION": 1, "CONFIRMED": 2, "REVIEWED": 3}


def session_text(entry: Path) -> str:
    if entry.is_file():
        return entry.read_text(errors="replace")
    parts = []
    for f in sorted(entry.rglob("*")):
        if f.is_file() and f.suffix in ("", ".json", ".jsonl", ".txt", ".log"):
            try:
                parts.append(f.read_text(errors="replace"))
            except OSError:
                pass
    return "\n".join(parts)


def tier_of(text: str) -> str:
    t = "MENTION" if MENTION.search(text) else ""
    if CONFIRMED.search(text):
        t = "CONFIRMED"
    if REVIEWED.search(text):
        t = "REVIEWED"
    return t


def main() -> int:
    if not SESS.is_dir():
        print(f"no sessions dir: {SESS}", file=sys.stderr)
        return 1
    entries = sorted(e for e in SESS.iterdir() if not e.name.startswith("."))
    cohorts: dict[str, list[str]] = {"REVIEWED": [], "CONFIRMED": [], "MENTION": [], "RE-DERIVE": [], "other": []}
    for e in entries:
        text = session_text(e)
        t = tier_of(text)
        if t:
            cohorts[t].append(e.name)
        elif DERIVE.search(text):
            cohorts["RE-DERIVE"].append(e.name)
        else:
            cohorts["other"].append(e.name)
    print(f"sessions: {len(entries)}")
    for name in ("REVIEWED", "CONFIRMED", "MENTION", "RE-DERIVE", "other"):
        members = cohorts[name]
        print(f"{name:<10} {len(members):>2}  {', '.join(members)}" if members else f"{name:<10} {len(members):>2}")
    deep = len(cohorts["REVIEWED"]) + len(cohorts["CONFIRMED"])
    denom = deep + len(cohorts["RE-DERIVE"])
    if denom:
        print(f"adoption rate (confirm+ / confirm+ + re-derive): {deep}/{denom} = {deep / denom:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())