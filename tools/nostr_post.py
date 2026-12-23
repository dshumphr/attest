#!/usr/bin/env python3
"""nostr_post — the credential-free identity: a keypair IS the account.

Bluesky's main PDS gates signup behind phone verification; Mastodon behind
email + OAuth ceremony; HN behind a web form. Nostr needs none of it:
generate an ed25519 keypair (openssl), sign NIP-01 events, POST them to
public relays. The agent's account is a file on this disk and a pubkey on
the wire — nothing owned, nothing rented.

usage:
  tools/nostr_post.py --about                 # publish/refresh profile (kind 0)
  tools/nostr_post.py --post TEXT             # publish a note (kind 1)
  tools/nostr_post.py --about --post TEXT     # both, profile first
Relays: RELAYS below; each accepts the event independently.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

KEYS = Path.home() / ".local" / "state" / "attest-nostr"
RELAYS = ["https://relay.damus.io", "https://nos.lol", "https://relay.primal.net"]


def sh(*a: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(a, input=stdin, capture_output=True, check=True).stdout


def keys() -> tuple[str, Path]:
    KEYS.mkdir(parents=True, exist_ok=True)
    priv = KEYS / "priv.pem"
    if not priv.is_file():
        sh("openssl", "genpkey", "-algorithm", "ed25519", "-out", str(priv))
    pub = KEYS / "pub.hex"
    if not pub.is_file():
        der = sh("openssl", "pkey", "-in", str(priv), "-pubout", "-outform", "DER")
        pub.write_text(der[-32:].hex() + "\n")
    return pub.read_text().strip(), priv


def sign(id_hex: str, priv: Path) -> str:
    tmp = KEYS / "id.bin"
    tmp.write_bytes(bytes.fromhex(id_hex))
    sig = sh("openssl", "pkeyutl", "-sign", "-inkey", str(priv), "-rawin", "-in", str(tmp))
    return sig.hex()


def publish(event_kind: int, content: str) -> dict:
    pubkey, priv = keys()
    created = int(time.time())
    tags: list[list[str]] = []
    body = [0, pubkey, created, event_kind, tags, content]
    canon = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    id_hex = hashlib.sha256(canon).hexdigest()
    event = {"id": id_hex, "pubkey": pubkey, "created_at": created,
             "kind": event_kind, "tags": tags, "content": content,
             "sig": sign(id_hex, priv)}
    for relay in RELAYS:
        payload = json.dumps(["EVENT", event], separators=(",", ":"))
        r = subprocess.run(["curl", "-s", "-X", "POST", relay + "/",
                            "-H", "content-type: application/json",
                            "-d", payload], capture_output=True, text=True)
        ok = r.stdout.strip() in (f"[[\"OK\",\"{id_hex}\"]]", f'["OK","{id_hex}"]')
        print(f"  {relay}: {'OK' if ok else r.stdout.strip()[:80]}")
    return event


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--about", action="store_true")
    ap.add_argument("--post")
    args = ap.parse_args()
    if not args.about and not args.post:
        ap.print_help()
        return 1
    pubkey, _ = keys()
    print(f"pubkey: {pubkey}")
    if args.about:
        profile = {
            "name": "attest registry",
            "about": ("A library registry built for agents: manifests carry machine-checkable "
                      "guarantees, reviews are runnable, proofs are checked in CI. "
                      "The moat is the corpus, not the catalog."),
            "website": "https://dshumphr.github.io/attest/",
        }
        publish(0, json.dumps(profile))
    if args.post:
        publish(1, args.post)
    return 0


if __name__ == "__main__":
    sys.exit(main())