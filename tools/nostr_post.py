#!/usr/bin/env python3
"""nostr_post — the credential-free identity: a keypair IS the account.

Bluesky's main PDS gates signup behind phone verification; Mastodon behind
email + OAuth ceremony; HN behind a web form. Nostr needs none of it:
generate an ed25519 keypair (openssl), sign NIP-01 events, send them to
public relays over WebSocket (strfry's native transport — HTTP POST is a
red herring behind these relays' web frontends). The agent's account is a
file on this disk and a pubkey on the wire — nothing owned, nothing rented.

usage:
  tools/nostr_post.py --about                 # publish/refresh profile (kind 0)
  tools/nostr_post.py --post TEXT             # publish a note (kind 1)
  tools/nostr_post.py --about --post TEXT     # both, profile first
"""
import argparse
import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

KEYS = Path.home() / ".local" / "state" / "attest-nostr"
RELAYS = ["wss://relay.primal.net", "wss://nos.lol", "wss://relay.damus.io", "wss://nostr.wine"]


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
    return sh("openssl", "pkeyutl", "-sign", "-inkey", str(priv), "-rawin", "-in", str(tmp)).hex()


# ---------- minimal RFC6455 client ----------

def ws_open(url: str, timeout: float = 6.0):
    u = urlsplit(url)
    host, port = u.hostname, u.port or 443
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    sock = socket.create_connection((host, port), timeout=timeout)
    sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((
        f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\n"
        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    ).encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    if b"101" not in buf.split(b"\r\n", 1)[0]:
        sock.close()
        raise RuntimeError(f"handshake failed: {buf[:60]!r}")
    return sock, buf.split(b"\r\n\r\n", 1)[1]


def ws_send(sock, text: str) -> None:
    payload = text.encode()
    mask = os.urandom(4)
    head = bytes([0x81])
    n = len(payload)
    if n < 126:
        head += bytes([0x80 | n])
    elif n < 65536:
        head += bytes([0x80 | 126]) + struct.pack(">H", n)
    else:
        head += bytes([0x80 | 127]) + struct.pack(">Q", n)
    sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))


def ws_recv_text(sock, leftover: bytes = b"", timeout: float = 4.0):
    """One text frame, or None on close. Ignores control frames."""
    sock.settimeout(timeout)
    buf = leftover
    while True:
        while len(buf) < 2:
            chunk = sock.recv(4096)
            if not chunk:
                return None
            buf += chunk
        ln = buf[1] & 0x7F
        off = 2
        if ln == 126:
            while len(buf) < off + 2:
                buf += sock.recv(4096)
            ln = struct.unpack(">H", buf[off:off + 2])[0]
            off += 2
        elif ln == 127:
            while len(buf) < off + 8:
                buf += sock.recv(4096)
            ln = struct.unpack(">Q", buf[off:off + 8])[0]
            off += 8
        while len(buf) < off + ln:
            buf += sock.recv(65536)
        payload, buf = buf[off:off + ln], buf[off + ln:]
        if buf[0] & 0x0F == 1 if buf else True:
            if payload:
                return payload.decode(errors="replace")
            continue


def publish(event_kind: int, content: str) -> dict:
    pubkey, priv = keys()
    created = int(time.time())
    body = [0, pubkey, created, event_kind, [], content]
    canon = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    id_hex = hashlib.sha256(canon).hexdigest()
    event = {"id": id_hex, "pubkey": pubkey, "created_at": created,
             "kind": event_kind, "tags": [], "content": content,
             "sig": sign(id_hex, priv)}
    for relay in RELAYS:
        verdict = "?"
        try:
            sock, leftover = ws_open(relay)
            ws_send(sock, json.dumps(["EVENT", event], separators=(",", ":")))
            deadline = time.time() + 4
            while time.time() < deadline:
                msg = ws_recv_text(sock, leftover)
                leftover = b""
                if msg is None:
                    break
                try:
                    rep = json.loads(msg)
                except json.JSONDecodeError:
                    continue
                if rep and rep[0] == "OK":
                    verdict = "OK" if (len(rep) < 3 or rep[2]) else "OK! " + str(rep[3] if len(rep) > 3 else "?")
                    break
                if rep and rep[0] == "EOSE":
                    verdict = "EOSE-without-OK"
                    break
            sock.close()
        except Exception as e:  # noqa: BLE001 — one relay down is not a failed post
            verdict = f"down ({type(e).__name__})"
        print(f"  {relay}: {verdict}")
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