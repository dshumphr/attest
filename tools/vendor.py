#!/usr/bin/env python3
"""One-command adoption: vendor a package manifest into a consumer repo.

Usage:
  python3 tools/vendor.py SLUG [--consumer DIR]

Copies packages/SLUG/manifest.json to DIR/vendor/attest/SLUG.json (the
lockfile-style distribution unit, spec/manifest.md), then prints the
consumer-review template and points at the drift check. Adoption friction
should be zero: the flywheel's first tooth is a vendored manifest and one
runnable review.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("slug")
    ap.add_argument("--consumer", default=".", help="consumer repo root (default: cwd)")
    args = ap.parse_args()

    src = ROOT / "packages" / args.slug / "manifest.json"
    if not src.is_file():
        print(f"no such package: {args.slug}", file=sys.stderr)
        return 1
    manifest = json.loads(src.read_text())

    dest_dir = Path(args.consumer).resolve() / "vendor" / "attest"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{args.slug}.json"
    shutil.copyfile(src, dest)

    print(f"vendored {manifest['name']} v{manifest['version']} (gv{manifest['guarantee_version']}) -> {dest}")
    print(f"  tier={manifest['tier']}  gotchas={len(manifest.get('gotchas', []))}")
    print()
    print("Next, leave the flywheel a tooth — append one consumer-workload review")
    print(f"to packages/{args.slug}/reviews.jsonl (shape-not-content), e.g.:")
    print(
        '  {"id": "rN", "author": "omp:<session>", "pinned": "%s",' % manifest["version"]
        + ' "workload": {"shape": "<your workload shape>", "note": "shape-not-content"},'
        + ' "check": "<a CHECKS name>", "params": {...}, "expected": "pass",'
        + ' "note": "<what your workload establishes>"}'
    )
    print()
    print("Then: python3 tools/check_deltas.py   (vendored vs registry drift)")
    return 0


if __name__ == "__main__":
    sys.exit(main())