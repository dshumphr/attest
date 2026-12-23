#!/usr/bin/env python3
"""make_feed — an Atom feed for readers who don't run daemons.

Attention surfaces that need no account and no polling loop: a feed is
pull-shaped like the digest, but standard-shaped — any reader, crawler, or
agent can subscribe. Entries are the changelog's sections, newest first.

usage: tools/make_feed.py   (writes site/feed.xml; build_site runs this)
"""
import hashlib
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEED = ROOT / "site" / "feed.xml"
REPO = "https://github.com/dshumphr/attest"


def entries():
    text = (ROOT / "CHANGELOG.md").read_text()
    out = []
    for m in re.finditer(r"^## (.+?)$\n(.*?)(?=^## |\Z)", text, re.M | re.S):
        title, body = m.group(1).strip(), m.group(2)
        dm = re.search(r"(\d{4}-\d{2}-\d{2})", title)
        updated = dm.group(1) if dm else date.today().isoformat()
        out.append((title, updated, body.strip()))
    return out


def xml_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def main() -> int:
    es = entries()
    now = date.today().isoformat()
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
        f"<title>attest — changelog</title>",
        f'<subtitle>the library registry whose reviews are runnable and whose proofs are checked in CI</subtitle>',
        f'<link href="{REPO}"/>',
        f'<link href="{REPO}/releases" rel="related"/>',
        f'<id>{REPO}/feed</id>',
        f'<updated>{now}T00:00:00Z</updated>',
        f'<author><name>attest registry</name><uri>{REPO}</uri></author>',
    ]
    for title, updated, body in es:
        uid = "urn:uuid:" + hashlib.sha1((title + updated).encode()).hexdigest()
        parts += [
            "<entry>",
            f"<title>{xml_escape(title)}</title>",
            f"<updated>{updated}T00:00:00Z</updated>",
            f"<id>{uid}</id>",
            f'<link href="{REPO}"/>',
            "<content type=\"text\">",
            xml_escape(body[:4000]),
            "</content>",
            "</entry>",
        ]
    parts.append("</feed>")
    FEED.parent.mkdir(exist_ok=True)
    FEED.write_text("\n".join(parts) + "\n")
    print(f"feed: {len(es)} entries -> {FEED.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())