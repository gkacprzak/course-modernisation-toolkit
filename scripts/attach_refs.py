#!/usr/bin/env python3
"""Attach verified footnote markers + a References list to built pages (any module).

Usage:  python3 attach_refs.py <module> [key]
        e.g. python3 attach_refs.py 5           # all pages in module 5
             python3 attach_refs.py 5 jupiter   # one page

Reads per-page reference configs from _work/module-N/refs/<key>.json
  { "refs": [ {fact_id, anchor, url, citation|label, doi?, is_paper?, include?, resolves?}, ... ] }
Inserts a <sup class="footnote">[n]</sup> after each anchor (tolerant matching; never inside a link),
then appends a numbered References <ol>. Prefers the ApJ "citation" over a plain "label". Operates on
full-page + mockup.

Fails loud (exit 1) and leaves the page untouched if any marker cannot be placed, or if the full page
is missing. A page that already has its References is skipped, but only after checking that its
markers and list still match the refs file; if they don't (an anchor was reworded, a ref was added or
removed), it exits 1 and asks for a rebuild (build_page.py) and a fresh attach.
"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B

MARKER = ' <sup class="footnote">[<a href="{url}" target="_blank" rel="noopener">{n}</a>]</sup>'


def _outside_link(c, e):
    """Move an insertion point that falls inside an <a>...</a> to just after it (no nested links)."""
    oa, ca = c.rfind('<a ', 0, e), c.rfind('</a>', 0, e)
    if oa != -1 and oa > ca:
        nc = c.find('</a>', e)
        if nc != -1:
            return nc + len('</a>')
    return e


def _attached_urls(c):
    """(urls carried by our in-text markers, urls in our References list) on an already-attached page."""
    markers = set(re.findall(r'<sup class="footnote">\[<a href="([^"]+)"', c))
    ol = re.search(r'<ol data-added-refs="1"[^>]*>(.*?)</ol>', c, re.S)
    listed = set(re.findall(r'<a href="([^"]+)"', ol.group(1))) if ol else set()
    return markers, listed


def process(P, key):
    """Attach one page's refs to its full page and mockup. Returns the number of problems (0 = clean)."""
    cfg = B.load_json(f"{P['refs']}/{key}.json")
    refs, dropped = B.included_refs(cfg["refs"])
    problems = 0
    order, labels = [], {}
    for r in refs:
        if r["url"] not in order:
            order.append(r["url"]); labels[r["url"]] = B.ref_label(r)
    for fname in (f"{key}--FULL-PAGE.html", f"{key}--MIDDLE-GROUND.html"):
        full = "FULL-PAGE" in fname
        path = os.path.join(P["full"] if full else P["mock"], fname)
        if not os.path.exists(path):
            if full:
                print(f"  MISSING {path}: build it first (build_page.py <mod> {key} fullpage)")
                problems += 1
            else:
                print(f"  (no mockup at {path}; skipped)")
            continue
        c = B.read_text(path)
        if 'data-added-refs="1"' in c:
            markers, listed = _attached_urls(c)
            want = set(order)
            if markers == want and listed == want:
                print(f"  [{fname}] already has its References ({len(want)}), unchanged")
                continue
            gaps = sorted(want - markers); extra = sorted((markers | listed) - want); unlisted = sorted(want - listed)
            print(f"  [{fname}] already attached but out of date with refs/{key}.json:"
                  + (f" no marker for {gaps};" if gaps else "") + (f" not listed {unlisted};" if unlisted else "")
                  + (f" no longer in refs {extra};" if extra else "")
                  + " rebuild the page (build_page.py) and attach again")
            problems += 1
            continue
        miss = []
        for r in refs:
            n = order.index(r["url"]) + 1
            s, e, cnt = B.find_span(c, r["anchor"])
            if cnt != 1:
                miss.append((r.get("fact_id", "?"), cnt)); continue
            e = _outside_link(c, e)
            c = c[:e] + MARKER.format(url=r["url"], n=n) + c[e:]
        if miss:
            tag = "  ".join(f"{m[0]}(cnt={m[1]})" for m in miss)
            print(f"  [{fname}] NOT WRITTEN: {len(miss)} marker(s) could not be placed: {tag}")
            problems += len(miss)
            continue
        items = "".join(f'<li>{labels[u]}. <a href="{u}" target="_blank" rel="noopener">{u}</a></li>\n' for u in order)
        ol = f'<ol data-added-refs="1" style="font-size: 0.88em; color: #444;">\n{items}</ol>\n'
        # If the page already carries the book's own References section (h2/h3), slot our numbered
        # footnote sources in right after that heading (one References section, ours first, then the
        # book's bibliography). Otherwise append a fresh References heading + list at the page foot.
        existing = re.search(r'<h[23][^>]*>\s*References\s*</h[23]>', c)
        if existing:
            ins = existing.end()
            c = c[:ins] + "\n" + ol + c[ins:]
        else:
            block = f'\n<hr />\n<h3>References</h3>\n{ol}'
            c = c + block if full else c.replace("</div></body></html>", block + "</div></body></html>", 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(c)
        print(f"  [{fname}] refs={len(order)} markers={len(refs)}/{len(refs)}")
    if dropped:
        print(f"  dropped {len(dropped)} (not included / unresolved): " + ", ".join(d.get('fact_id', '?') for d in dropped))
    return problems


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 1
    P = B.paths(sys.argv[1])
    if len(sys.argv) > 2:
        keys = [sys.argv[2]]
    else:
        keys = sorted(f[:-5] for f in os.listdir(P["refs"]) if f.endswith(".json"))
    problems = 0
    for k in keys:
        print("===", k)
        problems += process(P, k)
    # A miss means an anchor moved (usually a later reword) so a reference would lose its in-text
    # marker. The page is left untouched and every re-run fails the same way until the ref is
    # re-anchored, so the problem cannot hide behind an earlier successful attach.
    if problems:
        print(f"\n!!! {problems} reference problem(s) above: re-anchor the ref(s) or rebuild, then re-run.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
