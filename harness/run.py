#!/usr/bin/env python3
"""attest gate: validate manifests, replay reviews, prove falsification parity.

Green means:
  1. every manifest validates against spec/manifest.md,
  2. every fresh review replays to its recorded `expected` result,
  3. every package's impl_broken.py fails >= 1 check the real impl passes
     (falsification parity — spec/taxonomy.md rule 2).
  4. conformance: checks are deterministic (double-run) and covered — no
     orphan checks; every package carries a gotcha signal (expected-fail
     review or manifest gotchas).

Also regenerates index.json (stage-one search surface, spec/discovery.md).
Stdlib only (D9). Usage:
  python3 harness/run.py [--only SLUG]... [--no-index]
"""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "packages"

TIERS = {"observed", "tested", "property-tested", "fuzzed", "contracted", "proved"}
CHECKED = {"harness", "proof", "none"}
REQUIRED = [
    "name", "version", "guarantee_version", "tier", "summary", "language",
    "entry", "contracts", "envelope", "scope", "gotchas", "harness",
    "reviews", "announced", "maintainer", "license",
]
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SEMVER_RE = re.compile(r"\d+\.\d+\.\d+")


def load_module(path: Path, modname: str):
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validate_manifest(m: dict, pkgdir: Path) -> list[str]:
    errs = []
    for k in REQUIRED:
        if k not in m:
            errs.append(f"missing field: {k}")
    name = str(m.get("name", ""))
    if not SLUG_RE.fullmatch(name):
        errs.append(f"name {name!r} is not a lowercase-hyphen slug")
    if name and pkgdir.name != name:
        errs.append(f"name {name!r} != directory {pkgdir.name!r}")
    if not SEMVER_RE.fullmatch(str(m.get("version", ""))):
        errs.append(f"version {m.get('version')!r} is not X.Y.Z")
    gv = m.get("guarantee_version")
    if not isinstance(gv, int) or gv < 1:
        errs.append("guarantee_version must be an int >= 1")
    if m.get("tier") not in TIERS:
        errs.append(f"tier {m.get('tier')!r} not in taxonomy")
    summary = m.get("summary")
    if not isinstance(summary, str) or not (0 < len(summary) <= 280):
        errs.append("summary must be a string of 1..280 chars")
    for c in m.get("contracts") or []:
        cid = c.get("id", "?")
        if not all(k in c for k in ("id", "kind", "text", "checked")):
            errs.append(f"contract {cid} missing id/kind/text/checked")
        elif c["kind"] not in ("requires", "ensures"):
            errs.append(f"contract {cid} kind {c['kind']!r}")
        elif c["checked"] not in CHECKED:
            errs.append(f"contract {cid} checked {c['checked']!r}")
    for k in ("metric", "value", "workload", "measured_on", "date"):
        if not (m.get("envelope") or {}).get(k):
            errs.append(f"envelope missing: {k}")
    for k in ("applies", "not"):
        if not (m.get("scope") or {}).get(k):
            errs.append(f"scope missing: {k}")
    if not isinstance(m.get("gotchas"), list):
        errs.append("gotchas must be a list")
    for f in ("entry", "harness", "reviews"):
        if not (pkgdir / str(m.get(f, ""))).is_file():
            errs.append(f"{f} file missing")
    return errs


def run_package(pkgdir: Path) -> tuple[bool, list[str], dict]:
    """Returns (ok, detail_lines, index_entry)."""
    lines = []
    m = json.loads((pkgdir / "manifest.json").read_text())
    errs = validate_manifest(m, pkgdir)

    # --- reviews ---
    reviews = []
    rpath = pkgdir / str(m.get("reviews", "reviews.jsonl"))
    if rpath.is_file():
        for i, ln in enumerate(rpath.read_text().splitlines(), 1):
            if not ln.strip():
                continue
            try:
                reviews.append(json.loads(ln))
            except json.JSONDecodeError as e:
                errs.append(f"reviews.jsonl line {i}: bad JSON ({e.msg})")
    ids = [r.get("id") for r in reviews]
    if len(ids) != len(set(ids)):
        errs.append("review ids not unique")

    entry = {
        "name": m.get("name"), "version": m.get("version"),
        "guarantee_version": m.get("guarantee_version"), "tier": m.get("tier"),
        "summary": m.get("summary"), "scope_applies": (m.get("scope") or {}).get("applies"),
        "envelope": (m.get("envelope") or {}).get("metric"),
        "fresh_reviews": 0, "stale_reviews": 0,
    }

    if not errs:
        impl = load_module(pkgdir / str(m["entry"]), f"attest_{pkgdir.name}_impl")
        harness = load_module(pkgdir / str(m["harness"]), f"attest_{pkgdir.name}_harness")
        checks = getattr(harness, "CHECKS", None)
        if not isinstance(checks, dict) or not all(callable(v) for v in checks.values()):
            errs.append("harness.CHECKS must be a dict of callables")
        else:
            broken = None
            broken_red = 0
            broken_tried = 0
            fresh = stale = 0
            for r in reviews:
                rid, chk = r.get("id"), r.get("check")
                if chk not in (checks or {}):
                    errs.append(f"review {rid}: unknown check {chk!r}")
                    continue
                if r.get("expected") not in ("pass", "fail"):
                    errs.append(f"review {rid}: expected must be pass|fail")
                    continue
                pinned = str(r.get("pinned", ""))
                is_fresh = pinned == str(m.get("version"))
                try:
                    checks[chk](impl, r.get("params"))
                    actual = "pass"
                except Exception:
                    actual = "fail"
                try:
                    checks[chk](impl, r.get("params"))
                    again = "pass"
                except Exception:
                    again = "fail"
                if is_fresh and again != actual:
                    errs.append(f"review {rid}: non-deterministic check {chk!r}")
                if is_fresh:
                    fresh += 1
                    if actual != r["expected"]:
                        kind = "drift" if r["expected"] == "pass" else "fixed (gotcha no longer fails)"
                        errs.append(f"review {rid}: {kind} — expected {r['expected']}, got {actual}")
                    # falsification material: same params against the broken variant
                    if broken is None:
                        try:
                            broken = load_module(pkgdir / "impl_broken.py", f"attest_{pkgdir.name}_broken")
                        except Exception as e:
                            errs.append(f"impl_broken.py failed to load: {e}")
                            broken = False
                    if broken is not False:
                        broken_tried += 1
                        try:
                            checks[chk](broken, r.get("params"))
                        except Exception:
                            broken_red += 1
                else:
                    stale += 1
                    lines.append(f"  stale review {rid} (pinned {pinned}, now {m.get('version')}): replays as {actual} — reported, not gated")
            reviewed = {r.get("check") for r in reviews}
            orphans = sorted(set(checks) - {c for c in reviewed if c})
            if orphans:
                errs.append(f"orphan checks with no review: {', '.join(orphans)}")
            if not any(r.get("expected") == "fail" for r in reviews) and not m.get("gotchas"):
                errs.append("no gotcha signal: no expected-fail review and no manifest gotchas")
            entry["fresh_reviews"], entry["stale_reviews"] = fresh, stale
            if reviews and fresh == 0:
                errs.append("no fresh reviews (all pinned to older versions)")
            if broken_tried and broken_red == 0:
                errs.append(f"falsification parity: 0/{broken_tried} checks went red on impl_broken (tautological harness?)")
            entry["falsification"] = f"{broken_red}/{broken_tried} red on broken"

    ok = not errs
    head = (f"{'OK ' if ok else 'ERR'} {m.get('name', pkgdir.name):<22} "
            f"v{m.get('version', '?')} gv{m.get('guarantee_version', '?')}  "
            f"tier={m.get('tier', '?'):<16} reviews={len(reviews)}")
    if ok:
        head += f"  fresh={entry['fresh_reviews']} stale={entry['stale_reviews']}  {entry.get('falsification', '')}"
    return ok, [head] + lines, entry


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", action="append", default=[], metavar="SLUG")
    ap.add_argument("--no-index", action="store_true")
    args = ap.parse_args()

    if not PKG_DIR.is_dir():
        print("no packages/ directory", file=sys.stderr)
        return 1
    pkgs = sorted(p for p in PKG_DIR.iterdir() if (p / "manifest.json").is_file())
    if args.only:
        want = set(args.only)
        pkgs = [p for p in pkgs if p.name in want]
        missing = sorted(want - {p.name for p in pkgs})
        if missing:
            print(f"unknown package(s): {', '.join(missing)}", file=sys.stderr)
            return 1

    index, red = [], 0

    # stage 5 (optional): machine-check cited AnTT proofs when a checker binary exists.
    proof_cited = False
    for p in pkgs:
        if not (p / "manifest.json").is_file():
            continue
        try:
            contracts = json.loads((p / "manifest.json").read_text()).get("contracts") or []
        except json.JSONDecodeError:
            contracts = []
        if any(c.get("checked") == "proof" and "proofs/antt" in str(c.get("text", "")) for c in contracts):
            proof_cited = True
            break
    if proof_cited:
        antt = shutil.which("antt")
        if not antt:
            cand = Path.home() / "src/rattle/antt/target/release/antt"
            antt = str(cand) if cand.is_file() else None
        if antt:
            r = subprocess.run(
                [antt, "check", str(ROOT / "proofs/antt/src")],
                capture_output=True, text=True, cwd=str(ROOT / "proofs/antt"),
            )
            if r.returncode != 0:
                red += 1
                tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-12:])
                print(f"ERR antt: proof check refused (exit {r.returncode})\n{tail}")
            else:
                print("OK  antt: cited AnTT proofs machine-checked (antt check src)")
        else:
            print("SKIP antt: proofs cited, no checker binary (PATH or ~/src/rattle/antt/target/release/antt) — cite-only")
    for pkgdir in pkgs:
        try:
            ok, lines, entry = run_package(pkgdir)
        except Exception as e:  # manifest unreadable, etc.
            ok, lines, entry = False, [f"ERR {pkgdir.name:<22} crashed: {e}"], {"name": pkgdir.name}
        red += 0 if ok else 1
        index.append(entry)
        print("\n".join(lines))

    if not args.no_index and not args.only:
        out = {"generated": date.today().isoformat(), "packages": index}
        (ROOT / "index.json").write_text(json.dumps(out, indent=2) + "\n")
        print(f"\nindex.json regenerated ({len(index)} packages)")

    n = len(pkgs)
    print(f"gate: {n - red}/{n} packages green" + ("" if red == 0 else f" — {red} red"))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())