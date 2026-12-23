#!/usr/bin/env python3
"""Build the attest review site.

Renders every repo file (markdown subset -> HTML; code/data -> <pre> pages)
into site/, with a nav tree, a home page carrying the charter, live gate
output, the package table from index.json, and a corpus dashboard
(site/corpus.html: adoption telemetry, gotcha index, review browser, watch
list). Stdlib only.

Usage: python3 tools/build_site.py   (then serve site/ on :8092)
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
SKIP_DIRS = {".git", "site", "__pycache__"}

CSS = """
:root { --fg:#1a1a1a; --muted:#666; --border:#ddd; --bg:#fff; --code:#f5f5f4; --accent:#0b5fa5; }
@media (prefers-color-scheme: dark) { :root { --fg:#e8e8e6; --muted:#9a9a97; --border:#3a3a38; --bg:#191918; --code:#242422; --accent:#6db3f2; } }
* { box-sizing: border-box; }
body { margin:0; font:15px/1.55 system-ui, sans-serif; color:var(--fg); background:var(--bg); display:flex; }
nav { width:270px; flex:none; border-right:1px solid var(--border); padding:14px; position:sticky; top:0; height:100vh; overflow-y:auto; font-size:13px; }
nav .home { font-weight:700; text-decoration:none; color:var(--accent); display:block; margin-bottom:10px; }
nav .dir { margin:10px 0 2px; color:var(--muted); font-weight:600; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }
nav a { display:block; color:var(--fg); text-decoration:none; padding:1px 0; }
nav a:hover { color:var(--accent); }
main { flex:1; min-width:0; padding:26px 34px; max-width:980px; }
h1,h2,h3 { line-height:1.25; } h1 { margin-top:.2em; }
a { color:var(--accent); }
pre { background:var(--code); border:1px solid var(--border); border-radius:6px; padding:12px; overflow-x:auto; font-size:13px; }
code { background:var(--code); border-radius:4px; padding:1px 4px; font-size:.92em; }
pre code { background:none; padding:0; }
table { border-collapse:collapse; margin:12px 0; width:100%; font-size:14px; }
th,td { border:1px solid var(--border); padding:5px 9px; text-align:left; vertical-align:top; }
th { background:var(--code); }
blockquote { border-left:3px solid var(--border); margin:10px 0; padding:2px 14px; color:var(--muted); }
hr { border:none; border-top:1px solid var(--border); margin:18px 0; }
.meta { color:var(--muted); font-size:13px; }
.gate-ok { color:#1a7f37; font-weight:700; } .gate-bad { color:#b42318; font-weight:700; }
.chip { display:inline-block; border:1px solid var(--border); background:var(--code); border-radius:10px; padding:0 8px; font-size:12px; margin:2px 3px 2px 0; text-decoration:none; color:var(--fg); }
a.chip:hover { border-color:var(--accent); color:var(--accent); }
.gotcha { margin:10px 0; padding:8px 12px; border:1px solid var(--border); border-radius:6px; }
.bar { display:block; height:10px; background:var(--code); border-radius:3px; }
.bar > span { display:block; height:100%; border-radius:3px; }
tr.efail td:first-child { border-left:3px solid #b42318; }
 """


# ---------- markdown subset ----------

def inline(s: str, file_set: set, cur: Path) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<i>\1</i>", s)

    def link(m):
        return f'<a href="{md_link_url(m.group(2), file_set, cur)}">{m.group(1)}</a>'

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)


def md_link_url(href: str, file_set: set, cur: Path) -> str:
    if re.match(r"^[a-z]+://|^#|^mailto:", href):
        return href
    part = href.split("#")[0].rstrip("/")
    if not part:
        return href
    base = cur.parent
    try:
        rel = (base / part).relative_to(ROOT)
    except ValueError:
        return href
    for t in (Path(rel.as_posix()), Path(rel.as_posix() + ".md"),
              rel / "README.md", Path(rel.as_posix() + ".html"),
              Path(rel.as_posix() + ".txt"), Path(rel.as_posix() + ".jsonl")):
        if t in file_set:
            return quote(t.as_posix()) + ".html"
    return href


def render_md(text: str, file_set: set, cur: Path) -> str:
    front = ""
    if text.startswith("---\n"):
        end = text.find("\n---", 3)
        if end != -1:
            fm = " · ".join(l.strip() for l in text[4:end].splitlines() if l.strip())
            front = f'<p class="meta">skill metadata: {html.escape(fm)}</p>'
            text = text[end + 4:]
    out, para, lines, i = [], [], text.split("\n"), 0

    def flush():
        if para:
            out.append("<p>" + "<br>\n".join(inline(l, file_set, cur) for l in para) + "</p>")
            para.clear()

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            flush()
            buf = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(buf)) + "</code></pre>")
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", ln)
        if m:
            flush()
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{inline(m.group(2), file_set, cur)}</h{lvl}>")
            i += 1
            continue
        if re.match(r"^\s*(---+|\*\*\*+)\s*$", ln):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if ln.lstrip().startswith(">"):
            flush()
            buf = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                buf.append(lines[i].lstrip()[1:].lstrip())
                i += 1
            out.append("<blockquote><p>" + "<br>\n".join(inline(l, file_set, cur) for l in buf) + "</p></blockquote>")
            continue
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush()
            hdr = [c.strip() for c in ln.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            t = ["<table><thead><tr>"] + [f"<th>{inline(c, file_set, cur)}</th>" for c in hdr] + ["</tr></thead><tbody>"]
            for r in rows:
                t.append("<tr>" + "".join(f"<td>{inline(c, file_set, cur)}</td>" for c in r) + "</tr>")
            t.append("</tbody></table>")
            out.append("".join(t))
            continue
        m = re.match(r"^\s*([-*]|\d+\.)\s+(.*)", ln)
        if m:
            flush()
            tag = "ol" if m.group(1)[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                m2 = re.match(r"^\s*([-*]|\d+\.)\s+(.*)", lines[i])
                if not m2:
                    break
                items.append(f"<li>{inline(m2.group(2), file_set, cur)}</li>")
                i += 1
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
            continue
        if not ln.strip():
            flush()
            i += 1
            continue
        para.append(ln)
        i += 1
    flush()
    return front + "\n".join(out)


# ---------- collection & pages ----------

def collect() -> list[Path]:
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        files.append(rel)
    return files


def page_url(rel: Path) -> str:
    return quote(rel.as_posix()) + ".html"


def shell(title: str, nav: str, body: str) -> str:
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(title)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n"
            f"<nav>{nav}</nav>\n<main>{body}</main>\n</body>\n</html>\n")


def build_nav(files: list[Path]) -> str:
    groups: dict[str, list[Path]] = {}
    for rel in files:
        groups.setdefault(rel.parts[0] if len(rel.parts) > 1 else ".", []).append(rel)
    nav = ['<a class="home" href="index.html">&#9650; attest</a>',
           '<a href="corpus.html">corpus dashboard</a>']
    for g in sorted(groups, key=lambda k: (k == ".", k)):
        label = "repository root" if g == "." else g
        nav.append(f'<div class="dir">{html.escape(label)}</div>')
        for rel in sorted(groups[g], key=lambda p: p.as_posix()):
            name = rel.parts[-1] if g == "." else "/".join(rel.parts[1:])
            if name == "README.md":
                name = "/".join(rel.parts[:-1]) + "/" if len(rel.parts) > 1 else "README"
            nav.append(f'<a href="{page_url(rel)}">{html.escape(name)}</a>')
    return "\n".join(nav)


def text_page(rel: Path) -> str:
    body = html.escape((ROOT / rel).read_text(errors="replace"))
    return f"<h1>{html.escape(rel.as_posix())}</h1>\n<pre><code>{body}</code></pre>"


# ---------- corpus dashboard ----------

TIER_ORDER = ["REVIEWED", "CONFIRMED", "MENTION", "RE-DERIVE"]
TIER_COLORS = {"REVIEWED": "#0b5fa5", "CONFIRMED": "#1a7f37",
               "MENTION": "#9a6700", "RE-DERIVE": "#6639ba", "other": "#6e7781"}


def jsonl(path: Path) -> list[dict]:
    """One JSON object per line; absent file, bad lines, non-objects skipped."""
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def id_key(s: str) -> list:
    """Natural sort key so r2 precedes r10; tuple shape never mixes types."""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower())
            for t in re.split(r"(\d+)", s)]


def _num(v) -> int | float:
    return v if isinstance(v, (int, float)) else 0


def adoption_section(snapshots: list[dict]) -> str:
    out = ["<h2>Adoption over time</h2>"]
    if not snapshots:
        out.append('<p class="meta">No adoption snapshots yet — <code>feeds/corpus.jsonl</code> '
                   "is not present. The producer writes one snapshot per run; this page fills in "
                   "on the next site rebuild.</p>")
        return "\n".join(out)
    snaps = sorted(snapshots, key=lambda s: str(s.get("date", "")), reverse=True)
    heads = ["date"] + TIER_ORDER + ["other", "gotchas", "reviews", "packages"]
    t = ['<table><thead><tr>' + "".join(f"<th>{h}</th>" for h in heads)
         + "</tr></thead><tbody>"]
    series = {c: [] for c in TIER_ORDER + ["other"]}
    for s in snaps:
        tiers = s.get("tiers") if isinstance(s.get("tiers"), dict) else {}
        cells = [html.escape(str(s.get("date", "?")))]
        for k in TIER_ORDER:
            v = tiers.get(k)
            cells.append(html.escape(str(v)) if v is not None else "&ndash;")
            series[k].append(_num(v))
        other = sum(_num(v) for k, v in tiers.items() if k not in TIER_ORDER)
        series["other"].append(other)
        cells.append(str(other))
        for k in ("gotchas", "reviews", "packages"):
            v = s.get(k)
            cells.append(html.escape(str(v)) if v is not None else "&ndash;")
        t.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    t.append("</tbody></table>")
    out.append("".join(t))
    if len(snaps) > 1:
        b = ['<p class="meta">Tier bars — each bar is its share of the largest count seen for that tier:</p>',
             '<table><thead><tr><th>date</th><th>tier</th><th>count</th><th>share</th>'
             "</tr></thead><tbody>"]
        for s in snaps:
            date = html.escape(str(s.get("date", "?")))
            tiers = s.get("tiers") if isinstance(s.get("tiers"), dict) else {}
            for k in TIER_ORDER + ["other"]:
                n = (sum(_num(v) for kk, v in tiers.items() if kk not in TIER_ORDER)
                     if k == "other" else _num(tiers.get(k)))
                mx = max(series[k])
                pct = max(100.0 * n / mx, 2.0) if (mx and n > 0) else 0.0
                bar = (f'<span class="bar"><span style="width:{pct:.1f}%;'
                       f'background:{TIER_COLORS[k]}"></span></span>')
                b.append(f"<tr><td>{date}</td><td>{html.escape(k)}</td>"
                         f"<td>{n}</td><td>{bar}</td></tr>")
        b.append("</tbody></table>")
        out.append("".join(b))
    return "\n".join(out)


def gotcha_section(gotchas: list[dict], pkg_readmes: dict) -> str:
    out = ["<h2>Gotcha index</h2>",
           f'<p class="meta">{len(gotchas)} canon entries from <code>canon/gotchas.jsonl</code> '
           "— package sources link to the package README.</p>"]
    if not gotchas:
        out.append('<p class="meta">No canon gotchas yet.</p>')
        return "\n".join(out)
    for g in sorted(gotchas, key=lambda g: str(g.get("sig", ""))):
        chips = []
        for src in g.get("sources") or []:
            src = str(src)
            if src in pkg_readmes:
                chips.append(f'<a class="chip" href="{pkg_readmes[src]}">{html.escape(src)}</a>')
            else:
                chips.append(f'<span class="chip">{html.escape(src)}</span>')
        text = html.escape(str(g.get("text") or g.get("sig") or "?"))
        out.append(f'<div class="gotcha">{text}<br><span class="meta">sources: </span>'
                   + "".join(chips) + "</div>")
    return "\n".join(out)


def review_section(pkg_readmes: dict) -> str:
    out = ["<h2>Review browser</h2>",
           '<p class="meta">Every <code>reviews.jsonl</code> entry, per package. '
           'A red left edge marks an expected-fail (gotcha) review.</p>']
    pkgs_dir = ROOT / "packages"
    slugs = sorted(p.name for p in pkgs_dir.iterdir() if p.is_dir()) if pkgs_dir.is_dir() else []
    for slug in slugs:
        mpath = pkgs_dir / slug / "manifest.json"
        man = {}
        if mpath.is_file():
            try:
                man = json.loads(mpath.read_text(errors="replace"))
            except json.JSONDecodeError:
                man = {}
        name = html.escape(str(man.get("name", slug)))
        if slug in pkg_readmes:
            name = f'<a href="{pkg_readmes[slug]}">{name}</a>'
        out.append(f'<h3>{name} <span class="meta">tier: {html.escape(str(man.get("tier", "?")))}</span></h3>')
        reviews = jsonl(pkgs_dir / slug / "reviews.jsonl")
        if not reviews:
            out.append('<p class="meta">No reviews yet.</p>')
            continue
        rows = ['<table><thead><tr><th>id</th><th>author</th><th>check</th><th>expected</th>'
                "<th>workload shape</th><th>note</th></tr></thead><tbody>"]
        for r in sorted(reviews, key=lambda r: id_key(str(r.get("id", "")))):
            expected = str(r.get("expected", ""))
            ecell = (f'<td class="gate-bad">{html.escape(expected)}</td>' if expected == "fail"
                     else f"<td>{html.escape(expected)}</td>")
            wl = r.get("workload") if isinstance(r.get("workload"), dict) else {}
            shape = html.escape(str(wl.get("shape", "")))
            if wl.get("note"):
                shape += f'<br><span class="meta">{html.escape(str(wl["note"]))}</span>'
            cls = ' class="efail"' if expected == "fail" else ""
            rows.append(
                f"<tr{cls}>"
                f"<td>{html.escape(str(r.get('id', '')))}</td>"
                f"<td>{html.escape(str(r.get('author', '')))}</td>"
                f"<td><code>{html.escape(str(r.get('check', '')))}</code></td>"
                + ecell +
                f"<td>{shape}</td>"
                f"<td>{html.escape(str(r.get('note', '')))}</td>"
                "</tr>")
        rows.append("</tbody></table>")
        out.append("".join(rows))
    return "\n".join(out)


def watch_section() -> str:
    memo = page_url(Path("notes/limits-revisit-2026-12-19.md"))
    items = [
        f'Full memo: <a href="{memo}">limits revisit &mdash; 2026-12-19 (P5)</a> &mdash; verdict per limit: HOLDING / WATCH / BREACH.',
        f'<b>277/280 summary test</b> &mdash; env-config\u2019s summary sits at 277 of 280 characters; '
        f'the next manifest edit is the first real test of the budget as adoption criterion '
        f'(<a href="{memo}">memo &#167;7</a>).',
        f'<b>Within-canon dup threshold</b> &mdash; two consecutive within-canon exact-dup groups = '
        f'the dedupe layer is paying for itself; until then it is insurance and stays cheap '
        f'(<a href="{memo}">memo &#167;4</a>).',
        f'<b>Gate &gt;30s threshold</b> &mdash; full gate beyond ~30s, or review count &times;10, '
        f'puts diff-scoped reruns into the design (<a href="{memo}">memo &#167;3</a>).',
        '<b>AnTT issue #62</b> &mdash; <a href="https://github.com/anthropics/rattle/issues/62">'
        'anthropics/rattle#62</a>: toolkit partially landed (vendored skill, source build, '
        'no release asset); the tier-5 mechanism is proven on the order laws.',
        '<b>Tier 5 live</b> &mdash; <code>proofs/antt/src/Order.antt</code> machine-checked cold '
        '(5 admitted, 0 rejected, 0 holes); gate stage 5 runs it when the checker is present '
        'and says SKIP honestly when not; the antt CI job builds the checker from source.',
    ]
    return "<h2>Watch list</h2>\n<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def corpus_page(files: list[Path]) -> str:
    pkg_readmes = {rel.parts[1]: page_url(rel) for rel in files
                   if len(rel.parts) == 3 and rel.parts[0] == "packages" and rel.name == "README.md"}
    body = [
        "<h1>Corpus dashboard</h1>",
        '<p class="meta">The moat, made visible: adoption telemetry, the canon gotcha index, '
        "every review, and the limits watch list. Regenerate: <code>python3 tools/build_site.py</code>.</p>",
        adoption_section(jsonl(ROOT / "feeds" / "corpus.jsonl")),
        gotcha_section(jsonl(ROOT / "canon" / "gotchas.jsonl"), pkg_readmes),
        review_section(pkg_readmes),
        watch_section(),
    ]
    return "\n".join(body)


def main() -> int:
    files = collect()
    file_set = set(files)

    # live gate output on the home page
    gate = subprocess.run([sys.executable, "harness/run.py"], cwd=ROOT,
                          capture_output=True, text=True)
    gate_out = gate.stdout + (gate.stderr and f"\n{gate.stderr}" or "")

    OUT.mkdir(exist_ok=True)
    nav = build_nav(files)

    n_md = 0
    for rel in files:
        title = rel.as_posix()
        if rel.suffix == ".md":
            body = render_md((ROOT / rel).read_text(), file_set, rel)
            n_md += 1
        else:
            body = text_page(rel)
        dest = OUT / page_url(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(shell(title, nav, body))

    # home: charter + gate + package table
    index = json.loads((ROOT / "index.json").read_text()) if (ROOT / "index.json").is_file() else {"packages": []}
    readmes = {p.parts[0]: p for p in files if len(p.parts) == 2 and p.name == "README.md" and p.parts[0].startswith("packages")}
    rows = []
    for pkg in index.get("packages", []):
        name = pkg.get("name", "?")
        link = page_url(readmes[name]) if name in readmes else page_url(Path("index.json"))
        cls = "gate-ok" if pkg.get("tier") else ""
        rows.append(
            f"<tr><td><a href=\"{link}\">{html.escape(name)}</a></td>"
            f"<td>{html.escape(str(pkg.get('tier', '')))}</td>"
            f"<td>{html.escape(str(pkg.get('summary', '')))}</td>"
            f"<td>{html.escape(str(pkg.get('envelope', '')))}</td>"
            f"<td>{pkg.get('fresh_reviews', '?')} fresh / {pkg.get('stale_reviews', '?')} stale</td></tr>"
        )
    ok = "green" if gate.returncode == 0 else "RED"
    cls = "gate-ok" if gate.returncode == 0 else "gate-bad"
    home = [
        "<h1>attest</h1>",
        '<p class="meta">A library registry built for agents, not humans — review site. '
        "Regenerate: <code>python3 tools/build_site.py</code> · served by <code>attest-site.service</code> on :8092.</p>",
        render_md((ROOT / "README.md").read_text(), file_set, Path("README.md")),
        f'<h2>Gate</h2>\n<p class="{cls}">gate: {ok}</p>\n<pre><code>{html.escape(gate_out.strip())}</code></pre>',
        "<h2>Packages</h2>\n<table><thead><tr><th>Package</th><th>Tier</th><th>Guarantee summary</th>"
        "<th>Envelope</th><th>Reviews</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>",
    ]
    (OUT / "index.html").write_text(shell("attest — review site", nav, "\n".join(home)))

    # corpus dashboard
    (OUT / "corpus.html").write_text(shell("attest — corpus dashboard", nav, corpus_page(files)))
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_feed.py")],
                   capture_output=True, text=True, cwd=ROOT)

    print(f"site: {len(files) + 2} pages ({n_md} markdown) -> {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())