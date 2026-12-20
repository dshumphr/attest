#!/usr/bin/env python3
"""review_add — the cheap tooth: validate, replay, append, report.

Intake should cost one command, so the byproduct moment (a session that used
a package leaves evidence) is convenient instead of disciplined.

usage:
  tools/review_add.py SLUG --check NAME --params '{"k": v}' --shape "..."
                       [--note TEXT] [--expected pass|fail] [--author STR]
                       [--params-file F] [--canon] [--dry-run]

Contract (spec/review.md):
  * replays the review through the package harness BEFORE appending — a
    review that does not replay to its expected result is refused;
  * pins to the manifest's current version, so the review is fresh by birth;
  * --canon routes expected-fail (gotcha) reviews through the canon merge
    protocol (spec/canonicalization.md): same signature -> add a source;
    new signature -> one new entry; near-duplicates stay candidates.

Then prints the gate delta for the package, so the corpus growth and the
trust delta are visible in the same breath.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOP = set(
    "a an the is are was were be been being of to in on at for with not no and "
    "or but it its this that these those when if then than so as by from into "
    "over under only just very really".split()
)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def sig_of(text: str) -> frozenset:
    words = re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
    return frozenset(w for w in words if w not in STOP and len(w) > 2)


def next_id(reviews_path: Path) -> str:
    mx = 0
    if reviews_path.is_file():
        for ln in reviews_path.read_text().splitlines():
            if ln.strip():
                m = re.search(r"r(\d+)", json.loads(ln).get("id", ""))
                mx = max(mx, int(m.group(1)) if m else 0)
    return f"r{mx + 1}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("slug")
    ap.add_argument("--check", required=True)
    ap.add_argument("--params", help="inline JSON params")
    ap.add_argument("--params-file", help="JSON params from a file")
    ap.add_argument("--shape", required=True, help="workload shape (shape-not-content)")
    ap.add_argument("--note", default="")
    ap.add_argument("--expected", choices=("pass", "fail"), default="pass")
    ap.add_argument("--author", default=f"omp:review-add-{date.today().isoformat()}")
    ap.add_argument("--canon", action="store_true",
                    help="route an expected-fail gotcha through the canon merge protocol")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    pkg = ROOT / "packages" / args.slug
    if not (pkg / "manifest.json").is_file():
        print(f"no such package: {args.slug}", file=sys.stderr)
        return 1
    man = json.loads((pkg / "manifest.json").read_text())
    harness = load_module(pkg / "harness.py", f"ra_{args.slug}_h")
    impl = load_module(pkg / man["entry"], f"ra_{args.slug}_impl")
    checks = harness.CHECKS
    if args.check not in checks:
        print(f"unknown check {args.check!r}; have: {', '.join(sorted(checks))}", file=sys.stderr)
        return 1

    if args.params_file:
        params = json.loads(Path(args.params_file).read_text())
    else:
        params = json.loads(args.params or "{}")

    reviews_path = pkg / "reviews.jsonl"
    if reviews_path.is_file():
        for ln in reviews_path.read_text().splitlines():
            if ln.strip():
                json.loads(ln)  # fail loudly on a corrupt corpus line

    try:
        checks[args.check](impl, params)
        actual, err = "pass", None
    except Exception as e:  # noqa: BLE001 — the check's raise IS the result
        actual, err = "fail", e
    if actual != args.expected:
        print(f"REFUSED: check {args.check!r} replays as {actual!r}; review expects {args.expected!r}",
              file=sys.stderr)
        if err is not None:
            print(f"  check raised: {err}", file=sys.stderr)
        print("  (a review that does not replay does not enter the corpus)", file=sys.stderr)
        return 1

    review = {
        "id": next_id(reviews_path),
        "author": args.author,
        "pinned": man["version"],
        "workload": {"shape": args.shape, "note": "shape-not-content"},
        "check": args.check,
        "params": params,
        "expected": args.expected,
        "note": args.note,
    }
    line = json.dumps(review)
    if args.dry_run:
        print(line)
        return 0
    with reviews_path.open("a") as fh:
        fh.write(line + "\n")
    print(f"appended {review['id']} to {reviews_path.relative_to(ROOT)}")

    if args.canon and args.expected == "fail":
        canon = ROOT / "canon" / "gotchas.jsonl"
        entries = [json.loads(l) for l in canon.read_text().splitlines() if l.strip()] \
            if canon.is_file() else []
        s = sig_of(args.note or args.shape)
        hit = next((e for e in entries if sig_of(e["text"]) == s), None)
        if hit is not None:
            if args.author not in hit["sources"]:
                hit["sources"].append(args.author)
            print(f"canon: merged a source into: {hit['text'][:64]}...")
        else:
            entries.append({"sig": " ".join(sorted(s)), "text": args.note or args.shape,
                            "sources": [args.slug, args.author]})
            print("canon: new entry created (near-duplicates stay candidates)")
        canon.parent.mkdir(exist_ok=True)
        canon.write_text("".join(json.dumps(e) + "\n" for e in entries))

    r = subprocess.run([sys.executable, "harness/run.py", "--only", args.slug],
                       capture_output=True, text=True, cwd=ROOT)
    tail = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()][-3:]
    print("gate delta:")
    print("\n".join(tail))
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())