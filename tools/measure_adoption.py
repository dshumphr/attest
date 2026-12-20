#!/usr/bin/env python3
"""Adoption telemetry: registry-use vs re-derivation across omp sessions.

Scans ~/.omp/agent/sessions/** transcripts (recursive — subagent transcripts
nest inside their parent session's directory; token-usage.py method). A
top-level session entry counts as REGISTRY-USE when its transcripts touch the
attest registry (index.json, package manifests, harness runs, review appends).
RE-DERIVE-ONLY when it writes cache/retry/semver/pagination/date code with no
registry touch. Prints the cohort baseline; exit 0.
"""
import re
import sys
from pathlib import Path

SESS = Path.home() / ".omp/agent/sessions"

REGISTRY = re.compile(
    r"attest|index\.json|packages/[a-z0-9-]+/manifest\.json|harness/run\.py|reviews\.jsonl|vendor/attest"
)
DERIVE = re.compile(
    r"class \w*(Lru|LRU|Cache)\w*|def \w*retry\w*|backoff|strptime|parse_semver|def paginate|def parse_date|token.?bucket"
)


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


def main() -> int:
    if not SESS.is_dir():
        print(f"no sessions dir: {SESS}", file=sys.stderr)
        return 1
    entries = sorted(e for e in SESS.iterdir() if not e.name.startswith("."))
    reg, derive, other = [], [], []
    for e in entries:
        text = session_text(e)
        if REGISTRY.search(text):
            reg.append(e.name)
        elif DERIVE.search(text):
            derive.append(e.name)
        else:
            other.append(e.name)
    n = len(entries)
    print(f"sessions: {n}")
    print(f"registry-use:   {len(reg)}")
    for name in reg:
        print(f"  + {name}")
    print(f"re-derive-only: {len(derive)}")
    for name in derive:
        print(f"  - {name}")
    print(f"unrelated:      {len(other)}")
    denom = len(reg) + len(derive)
    if denom:
        print(f"adoption rate (registry / registry+derive): {len(reg)}/{denom} = {len(reg) / denom:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())