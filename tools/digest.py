#!/usr/bin/env python3
"""attest digest: what moved since the last digest (or --since DATE).

The weekly-report mechanism: one command that answers "what happened while
nobody was looking" — cohort movement, corpus growth, canon growth, guarantee
bumps, gate status. Any session that touches attest runs this and reports in
a few lines (AGENTS.md, standing duties); --mark baselines after reporting.

usage: tools/digest.py [--since YYYY-MM-DD] [--mark]
"""
import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = ROOT / "feeds" / ".last-digest"


def sh(*a: str) -> str:
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT).stdout


def jsonl(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    out = []
    for ln in p.read_text().splitlines():
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--since", help="YYYY-MM-DD; default: last mark, else epoch")
    ap.add_argument("--mark", action="store_true", help="baseline today after reporting")
    args = ap.parse_args()

    since = args.since or (MARK.read_text().strip() if MARK.is_file() else "1970-01-01")
    snaps = [s for s in jsonl(ROOT / "feeds" / "corpus.jsonl") if s.get("date", "") > since]
    deltas = [d for d in jsonl(ROOT / "feeds" / "delta.jsonl") if d.get("date", "") > since]
    commits = [l for l in sh("git", "log", "--oneline", f"--since={since}", "--", ".").splitlines() if l.strip()]
    canon_n = len(jsonl(ROOT / "canon" / "gotchas.jsonl"))
    reviews_n = sum(1 for f in (ROOT / "packages").glob("*/reviews.jsonl")
                    for ln in f.read_text().splitlines() if ln.strip())
    gate_out = sh(sys.executable, "harness/run.py")
    gate_line = [l for l in gate_out.splitlines() if l.startswith("gate:")][-1:] or ["gate: ?"]

    print(f"attest digest — since {since}")
    print(f"  snapshots: {len(snaps)}" + (f"  latest {snaps[-1]['date']}" if snaps else ""))
    if len(snaps) >= 2:
        a, b = snaps[0], snaps[-1]
        ta, tb = a.get("tiers", {}), b.get("tiers", {})
        move = {k: (ta.get(k, 0), tb.get(k, 0)) for k in tb
                if tb.get(k, 0) != ta.get(k, 0)}
        print(f"  cohort movement: {move or 'none'}")
        print(f"  reviews: {a.get('reviews')} -> {b.get('reviews')}   "
              f"gotchas: {a.get('gotchas')} -> {b.get('gotchas')}")
    else:
        print(f"  reviews now: {reviews_n}   canon gotchas now: {canon_n}")
    if deltas:
        print(f"  delta-feed entries in window: {len(deltas)}")
        for d in deltas[-5:]:
            print(f"    - {d.get('package')}: {d.get('kind')}: {str(d.get('detail'))[:60]}")
    else:
        print("  delta-feed entries in window: 0")
    print(f"  commits in window: {len(commits)}" + (f"  head {commits[0][:40]}" if commits else ""))
    print(f"  {gate_line[0]}")
    if args.mark:
        MARK.write_text(date.today().isoformat() + "\n")
        print("  (baselined to today)")
    return 0


if __name__ == "__main__":
    sys.exit(main())