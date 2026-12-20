#!/usr/bin/env python3
"""Harvest gotcha-shaped sentences from session transcripts.

Negative knowledge is the half of the moat weights can't regenerate, and it
hides in prose: "the trap is…", "watch out…", "classic mistake…". This scans
every session transcript for marker sentences, dedupes, and prints them with
session ids for curation into canon/gotchas.jsonl.
"""
import re
import sys
from pathlib import Path

SESS = Path.home() / ".omp/agent/sessions"
MARKER = re.compile(
    r"[^.\n]*(gotcha|footgun|trap|surprising|beware|bit us|classic mistake|the catch|watch out|naive|silently)[^.\n]*\.",
    re.IGNORECASE,
)
SKIP = re.compile(r"^\s*(#|//|\||\+|-|\d+\.)")  # code/table noise


def main() -> int:
    if not SESS.is_dir():
        print(f"no sessions dir: {SESS}", file=sys.stderr)
        return 1
    seen: dict[str, list[str]] = {}
    for entry in sorted(e for e in SESS.iterdir() if not e.name.startswith(".")):
        files = [entry] if entry.is_file() else sorted(entry.rglob("*"))
        for f in files:
            if not f.is_file() or f.suffix not in ("", ".json", ".jsonl", ".txt", ".log"):
                continue
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in MARKER.finditer(text):
                sent = m.group(0).strip()
                if len(sent) < 25 or SKIP.match(sent):
                    continue
                key = re.sub(r"\W+", " ", sent.lower()).strip()[:80]
                if key not in seen:
                    seen[key] = [entry.name, sent]
    for key, (sess, sent) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        print(f"[{sess}] {sent}")
    print(f"\n{len(seen)} candidate gotcha sentences")
    return 0


if __name__ == "__main__":
    sys.exit(main())