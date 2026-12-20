#!/usr/bin/env python3
"""Vendored-manifest drift check: ~/src/*/vendor/attest/*.json vs the registry.

The push channel made real: consumers vendor a manifest (lockfile-style) and
this reports what changed under them — guarantee_version, tier, version —
in the delta-feed vocabulary (spec/discovery.md).

Exit 0 when nothing is ahead or missing (behind = informational deltas).
Exit 1 when a vendored manifest is newer than the registry (consumer drifted
forward) or names an unknown package.
"""
import json
import sys
from pathlib import Path

SRC = Path.home() / "src"
REG = Path(__file__).resolve().parent.parent / "packages"


def main() -> int:
    vendored = sorted(SRC.glob("*/vendor/attest/*.json"))
    if not vendored:
        print("no vendored manifests found (~/src/*/vendor/attest/*.json)")
        return 0
    bad = 0
    for v in vendored:
        vm = json.loads(v.read_text())
        name = vm.get("name", "?")
        reg_path = REG / name / "manifest.json"
        who = v.relative_to(SRC).parts[0]
        if not reg_path.is_file():
            print(f"AHEAD/UNKNOWN {who}: {name} not in registry")
            bad += 1
            continue
        rm = json.loads(reg_path.read_text())
        deltas = []
        for field in ("guarantee_version", "tier", "version"):
            if vm.get(field) != rm.get(field):
                deltas.append(f"{field}: {vm.get(field)} -> {rm.get(field)}")
        if vm.get("guarantee_version", 0) > rm.get("guarantee_version", 0):
            print(f"AHEAD {who}/{name}: vendored gv {vm['guarantee_version']} > registry {rm.get('guarantee_version')}")
            bad += 1
            continue
        if deltas:
            print(f"BEHIND {who}/{name}: " + "; ".join(deltas))
        else:
            print(f"match {who}/{name} (gv {rm.get('guarantee_version')})")
    print(f"check_deltas: {len(vendored)} vendored, {bad} problematic")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())