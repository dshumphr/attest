#!/usr/bin/env python3
"""Canonicalization report: near-duplicate gotchas across canon index + manifests.

Signature = sorted content-word set (stopwords dropped, lowercased). Two
gotchas with the same signature are ONE gotcha with N sources — the merge is
a source-count increment, never a second entry (sublinear-merge invariant,
spec/canonicalization.md). Near-duplicates (Jaccard >= 0.6) are printed as
merge candidates for a human/agent decision, never auto-merged.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOP = set("a an the is are was were be been being of to in on at for with not no and or but it its this that these those when if then than so as by from into over under only just very really".split())


def sig(text: str) -> frozenset[str]:
    words = re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
    return frozenset(w for w in words if w not in STOP and len(w) > 2)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main() -> int:
    entries = []  # (origin, text)
    canon = ROOT / "canon/gotchas.jsonl"
    if canon.is_file():
        for ln in canon.read_text().splitlines():
            if ln.strip():
                e = json.loads(ln)
                entries.append((f"canon[{','.join(e.get('sources', []))}]", e["text"]))
    for m in sorted((ROOT / "packages").glob("*/manifest.json")):
        man = json.loads(m.read_text())
        for g in man.get("gotchas", []):
            entries.append((man["name"], g))

    exact: dict[frozenset[str], list[tuple[str, str]]] = {}
    for origin, text in entries:
        exact.setdefault(sig(text), []).append((origin, text))
    dups = {k: v for k, v in exact.items() if len(v) > 1}
    for k, v in dups.items():
        print(f"EXACT DUP ({len(v)} sources):")
        for origin, text in v:
            print(f"    {origin}: {text}")

    keys = list(exact)
    near = 0
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            s = jaccard(keys[i], keys[j])
            if 0.6 <= s < 1.0:
                near += 1
                print(f"NEAR {s:.2f}: {sorted(exact[keys[i]])[0][1][:70]!r} ~ {sorted(exact[keys[j]])[0][1][:70]!r}")
    print(f"dedupe_canon: {len(entries)} gotchas, {len(dups)} exact dup groups, {near} near pairs")
    return 0


if __name__ == "__main__":
    sys.exit(main())