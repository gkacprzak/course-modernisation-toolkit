#!/usr/bin/env python3
"""Generate a REVIEW-ONLY redline (track-changes) view of a page's modernisation.

Usage:  python3 build_redline.py <module> <key>
Writes  Module-N-.../changes-highlighted/<key>--CHANGES.html

Built by running the SAME edit pipeline as the mockup and full page (build_lib.apply_page) with a writer
that records each edit, so the highlighting is exact and cannot drift from what ships:
  BLUE  <ins> / .added-block      = added (hero, additions, objectives box, self-checks, figures, references)
  RED   <del> / .removed-block    = removed/replaced (old wording, the replaced title/figures, removed items)
  DOTTED <ins>/<del> (class auto) = house-style changes made by the finalise pass (spelling, dashes)
  BLACK                           = unchanged original text, in context
Corrected sentences and raw edits get a word-level diff, so small fixes highlight only the changed words.

Safety net: the page is also built plainly, and if stripping the redline markup does not give exactly
that plain build, nothing is written and the script exits 1 (as it does for any unplaced edit).
Renders like the mockup (built from the export, so retained images show locally). NOT for Canvas.
"""
import bisect, difflib, html, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B
import equations as E
import equation_sheet as S

SENT = re.compile(B.SENTINEL)
PAIR = re.compile(r'<!--rl:(\d+):ins-->(.*?)<!--rl:\1:end-->', re.S)
OPEN = re.compile(r'<!--rl:\d+:ins-->')
CLOSE = re.compile(r'<!--rl:\d+:end-->')
TOK = re.compile(r'<[^>]+>|\s+|[^<\s]+')       # a whole tag, a whitespace run, or a word


def added(h):
    return f'<div class="added-block">{h}</div>'


def removed(h):
    if re.match(r'\s*<li\b', h):            # a removed list item stays in its list, struck through
        return re.sub(r'<li\b', '<li class="removed-li"', h, count=1)
    return f'<div class="removed-block"><span class="rtag">REMOVED / REPLACED</span>{h}</div>'


def _is_img(t):
    return t[:4].lower() == '<img'


def _text(toks, imgs=False):
    """The words in a token run. With imgs, each image counts as content too (named by its src), so
    swapping or adding an image (an equation, say) is a change rather than "only tags moved"."""
    return ''.join((f'[image {B.img_attrs(t).get("src", "")}]' if imgs and _is_img(t) else t)
                   for t in toks if imgs and _is_img(t) or not t.startswith('<'))


def _wrap_text(toks, open_, close_, imgs=False):
    """Wrap each run of text tokens; tags (and so every attribute) pass through untouched. With imgs,
    each image is wrapped too, so an added equation is highlighted like added words."""
    out, run = [], []
    def flush():
        if run:
            s = ''.join(run)
            out.append(open_ + s + close_ if s.strip() else s)
            run.clear()
    for t in toks:
        if imgs and _is_img(t):
            flush(); out.append(open_ + t + close_)
        elif t.startswith('<'):
            flush(); out.append(t)
        else:
            run.append(t)
    flush()
    return ''.join(out)


def word_diff(old, new, cls=''):
    """Inline word-level diff of two HTML fragments: new tags are kept, changed words marked."""
    a = f' class="{cls}"' if cls else ''
    o, n = TOK.findall(old), TOK.findall(new)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, o, n, autojunk=False).get_opcodes():
        if op == 'equal' or _text(o[i1:i2], True) == _text(n[j1:j2], True):    # only tags moved
            out.append(''.join(n[j1:j2])); continue
        gone = ''.join('[image]' if _is_img(t) else t for t in o[i1:i2] if _is_img(t) or not t.startswith('<'))
        if gone.strip():
            out.append(f'<del{a}>{gone}</del>')
        out.append(_wrap_text(n[j1:j2], f'<ins{a}>', '</ins>', imgs=True))
    return ''.join(out)


def eq_change(old, new):
    """An image replaced by a Canvas equation, shown inline (equations sit inside <p>/<strong>, where a
    block would break the paragraph): the old image's alt struck through, then the rendered equation."""
    a = B.img_attrs(old)
    label = a.get("alt") or B.img_locator(a)
    return (f'<span class="eq-old"><span class="rtag">OLD IMAGE</span> <code>{html.escape(label)}</code></span> '
            f'<span class="eq-new">{new}</span>')


def link_equations(c, items):
    """After each converted image on the rendered redline: a link to its card on the module's equations
    sheet (equations.py review writes it), and a warning mark when its LaTeX raised an automatic check.
    The redline's conversions and the sheet's conversion items are both in page order, one to one."""
    conv = [it for it in items if it["kind"] in ("equation", "symbol")]
    out, pos, n = [], 0, 0
    for m in re.finditer(r'<span class="eq-new">', c):
        if m.start() < pos:
            continue
        end = c.index("</span>", m.end()) + len("</span>")
        out.append(c[pos:end])
        if n < len(conv):
            it = conv[n]
            warn = B.lint_latex(it["latex"]) if it.get("latex") else []
            if warn:
                out.append(f'<span class="eq-warn" title="{html.escape("; ".join(warn))}">&#9888;</span>')
            out.append(f'<a class="eq-link" href="equations.html#{S.anchor(it["key"])}" '
                       f'title="this equation on the module\'s equations sheet">sheet</a>')
        n += 1
        pos = end
    out.append(c[pos:])
    return "".join(out)


def auto_diff(before, after):
    """Mark what the finalise pass changed in the text OUTSIDE the recorded edits (inside them, each
    edit's own diff already shows the final wording). Line diff first, then words within changed
    lines, which keeps long pages fast; tags are single tokens so no markup lands in an attribute."""
    bl, al = before.splitlines(True), after.splitlines(True)
    out, depth = [], 0
    def emit(toks):
        nonlocal depth
        for t in toks:
            if OPEN.fullmatch(t): depth += 1
            elif CLOSE.fullmatch(t): depth -= 1
        out.append(''.join(toks))
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, bl, al, autojunk=False).get_opcodes():
        if op == 'equal':
            emit(TOK.findall(''.join(al[j1:j2]))); continue
        o, n = TOK.findall(''.join(bl[i1:i2])), TOK.findall(''.join(al[j1:j2]))
        for op2, a1, a2, b1, b2 in difflib.SequenceMatcher(None, o, n, autojunk=False).get_opcodes():
            if op2 == 'equal' or depth > 0 or _text(o[a1:a2]) == _text(n[b1:b2]):
                emit(n[b1:b2]); continue
            gone = _text(o[a1:a2])
            if gone.strip():
                out.append(f'<del class="auto">{gone}</del>')
            out.append(_wrap_text(n[b1:b2], '<ins class="auto">', '</ins>'))
    return ''.join(out)


class Redline(B.Plain):
    """Records every edit apply_page makes: the new HTML stays in place between two placeholder
    comments, and whatever it replaced is stored aside (so old wording can never collide with a later
    anchor). render() turns the placeholders into the coloured blocks and diffs."""
    def __init__(self):
        self.store, self.before = {}, None

    def _open(self, kind, old):
        i = len(self.store) + 1
        self.store[i] = (kind, old)
        return i

    def replace(self, c, s, e, new, kind):
        i = self._open(kind, c[s:e])
        return c[:s] + f'<!--rl:{i}:ins-->{new}<!--rl:{i}:end-->' + c[e:]

    def insert(self, c, pos, new, kind):
        i = self._open(kind, None)
        return c[:pos] + f'<!--rl:{i}:ins-->{new}<!--rl:{i}:end-->' + c[pos:]

    def find_exact(self, c, needle):
        """Exact matches as the plain build would see them: placeholders are ignored, offsets mapped back."""
        parts, starts, raws, clean_len, last = [], [], [], 0, 0
        for m in SENT.finditer(c):
            parts.append(c[last:m.start()]); starts.append(clean_len); raws.append(last)
            clean_len += m.start() - last; last = m.end()
        parts.append(c[last:]); starts.append(clean_len); raws.append(last)
        def raw(ci):
            k = bisect.bisect_right(starts, ci) - 1
            return raws[k] + (ci - starts[k])
        return [(raw(s), raw(e - 1) + 1) for s, e in B.Plain.find_exact(self, ''.join(parts), needle)]

    def finalised(self, before, after):
        self.before = before
        return after

    def render(self, c):
        def repl(m):
            kind, old = self.store[int(m.group(1))]
            new = self.render(m.group(2))
            if old is None:
                return added(new)
            old = SENT.sub('', old)
            if kind == "diff":
                return '<span class="edit">' + word_diff(old, new) + '</span>'
            if kind == "eq":
                return eq_change(old, new)
            if kind == "attr":                # an attribute only (an equation's line centred): shown as the new tag
                return new
            if kind == "hero":
                return added(new) + removed(old)
            return removed(old) + (added(new) if new.strip() else '')
        return SENT.sub('', PAIR.sub(repl, c))      # drop any half-pair left by overlapping edits


def _first_diff(a, b):
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return i, a[max(0, i - 60):i + 60], b[max(0, i - 60):i + 60]


def build_redline(mod, key):
    """Write the redline for one page. Returns the exit code: 0 written, 1 refused."""
    P = B.paths(mod)
    spec = B.load_json(f"{P['specs']}/{key}.json")
    cfg = B.load_json(f"{P['work']}/build_{key}.json")
    out = f"{P['deliver']}/changes-highlighted/{key}--CHANGES.html"
    src = B.read_text(f"{P['work']}/{spec['_file']}.html")   # export: images render

    plain, report = B.apply_page(src, spec, cfg, "redline", mod)
    mk = Redline()
    red, report_r = B.apply_page(src, spec, cfg, "redline", mod, mk=mk)
    report = report or report_r
    if report:
        print("!!! UNAPPLIED / AMBIGUOUS (redline not written):")
        for r in report:
            print(f"    count={r[1]}  {r[0]}")
        return 1
    if SENT.sub('', red) != plain:
        i, a, b = _first_diff(SENT.sub('', red), plain)
        print(f"!!! redline drift at char {i} (redline not written):\n    redline: {a!r}\n    build:   {b!r}")
        return 1

    links = lambda s: set(re.findall(r'<a\b[^>]*\bhref="([^"]+)"', s))
    gone_links = sorted(links(mk.before) - links(red))
    c = mk.render(auto_diff(mk.before, red))
    c = link_equations(c, E.assign_keys(f"{P['slug']}/{key}", E.review_items(src, spec)))

    # references: the list attach_refs will add (markers omitted here for readability)
    refp = f"{P['refs']}/{key}.json"
    if os.path.exists(refp):
        refs, _ = B.included_refs(B.load_json(refp)["refs"])
        order, lbl = [], {}
        for r in refs:
            if r["url"] not in order:
                order.append(r["url"]); lbl[r["url"]] = B.ref_label(r)
        items = "".join(f'<li>{lbl[u]}. <a href="{u}" target="_blank" rel="noopener">{u}</a></li>\n' for u in order)
        c += added(f'<hr /><h3>References ({len(order)})</h3><ol style="font-size:.9em;color:#444;">{items}</ol>')

    c = B.finalise_figures(c)
    c = re.sub(r'\?canvas_download=1(?:&amp;canvas_qs_wrap=1)?', '', c)
    c = c.replace('src="viewer/files/', f'src="{B.EXPORT_REL}').replace(' data-decorative="true"', '')

    n_add = c.count('class="added-block"'); n_del = c.count('class="removed-block"') + c.count('class="removed-li"')
    n_ins = c.count('<ins>'); n_dl = c.count('<del>'); n_auto = c.count('<ins class="auto">') + c.count('<del class="auto">')
    n_eq = c.count('class="eq-new"')
    n_eq_img = c.count('<span class="eq-new"><img class="equation_image"')
    n_sym = n_eq - n_eq_img
    sym_log = f" symbols={n_sym}" if n_sym else ""
    eq_css = ("\n .eq-link { font-size:.68em; vertical-align:super; margin-left:4px; }"
              " .eq-warn { color:#b31a0b; margin-left:3px; cursor:help; }" if n_eq else "")
    sheet_note = (' Each converted image links to the module\'s <a href="equations.html">equations sheet</a> '
                  '(equations.py review writes it); &#9888; marks an automatic check on the LaTeX.' if n_eq else "")
    eq_legend = (f"{n_eq} images converted to equations" if not n_sym else
                 f"{n_eq} images converted ({n_eq_img} to equations, {n_sym} symbol(s) typed as text)")
    link_note = ""
    if gone_links:
        lis = "".join(f"<li><code>{u}</code></li>" for u in gone_links)
        link_note = f'<div class="legend">Links removed or repointed by the finalise pass ({len(gone_links)}):<ul>{lis}</ul></div>'
    shell = f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CHANGES &mdash; {spec['_title']}</title><style>
 body {{ font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; line-height:1.6; color:#1a1a1a; background:#f4f4f6; margin:0; }}
 .wrap {{ max-width:860px; margin:0 auto; padding:20px 22px 90px; background:#fff; }}
 .banner {{ background:#5a1e02; color:#fff; padding:10px 16px; font-size:14px; position:sticky; top:0; z-index:5; }}
 .legend {{ background:#fbfbe8; border:1px solid #e3e3b0; padding:8px 14px; margin:14px 0; font-size:13px; border-radius:6px; }}
 .legend b {{ padding:0 4px; }}
 ins {{ color:#0b48b3; background:#e5eeff; text-decoration:none; padding:0 1px; border-radius:2px; }}
 del {{ color:#b31a0b; background:#ffe7e3; text-decoration:line-through; padding:0 1px; border-radius:2px; }}
 ins.auto {{ background:none; border-bottom:1px dotted #0b48b3; }} del.auto {{ background:none; }}
 .added-block {{ border-left:4px solid #1560d4; background:#eef4ff; padding:4px 14px; margin:12px 0; border-radius:0 6px 6px 0; position:relative; }}
 .added-block::before {{ content:"ADDED"; position:absolute; top:-9px; left:10px; background:#1560d4; color:#fff; font-size:10px; font-weight:700; padding:1px 6px; border-radius:3px; letter-spacing:.06em; }}
 .removed-block {{ border-left:4px solid #c0271a; background:#fff3f1; padding:4px 14px; margin:12px 0; border-radius:0 6px 6px 0; opacity:.78; }}
 .removed-block .rtag {{ display:inline-block; background:#c0271a; color:#fff; font-size:10px; font-weight:700; padding:1px 6px; border-radius:3px; letter-spacing:.06em; margin:2px 0; }}
 .removed-block img {{ filter:grayscale(70%); opacity:.55; }}
 li.removed-li {{ color:#b31a0b; background:#ffe7e3; text-decoration:line-through; }}
 .eq-old {{ color:#b31a0b; background:#ffe7e3; padding:0 3px; border-radius:3px; }} .eq-old code {{ text-decoration:line-through; font-size:.85em; }}
 .eq-old .rtag {{ background:#c0271a; color:#fff; font-size:9px; font-weight:700; padding:0 4px; border-radius:3px; letter-spacing:.05em; }}
 .eq-new {{ outline:2px solid #1560d4; outline-offset:2px; border-radius:3px; }}{eq_css}
 h2 {{ font-size:1.6em; margin-top:1.3em; color:#0b3d5c; }} h3 {{ font-size:1.2em; color:#134c73; }}
 figure {{ margin:14px auto; text-align:center; }} figure img {{ max-width:100%; max-height:360px; width:auto; height:auto; border-radius:6px; box-shadow:0 1px 5px rgba(0,0,0,.15); }}
 figcaption {{ font-size:.85em; color:#555; }} hr {{ border:0; border-top:1px solid #e2e2e2; margin:20px 0; }}
 table {{ border-collapse:collapse; margin:10px auto; }} td,th {{ border:1px solid #ccc; padding:4px 8px; }}
 a.lexicon-term {{ color:#1a6; text-decoration:none; border-bottom:1px dotted #1a6; }}
</style></head><body>
<div class="banner"><strong>CHANGES / REDLINE &mdash; {spec['_title']}</strong> &nbsp; REVIEW ONLY, do not paste into Canvas (use the file in <code>full-page/</code> for that).</div>
<div class="wrap">
<div class="legend">Legend: <b><ins>blue = added</ins></b> &middot; <b><del>red struck = removed / replaced</del></b> &middot; <b><ins class="auto">dotted = house-style change</ins></b> (spelling, dashes) &middot; black = unchanged original text. Blocks marked <span style="color:#1560d4;font-weight:700;">ADDED</span> / <span style="color:#c0271a;font-weight:700;">REMOVED</span>. This page: {n_add} added blocks, {n_del} removed/replaced blocks, {n_ins} inline insertions, {n_dl} inline deletions, {n_auto} house-style changes, {eq_legend}.{sheet_note}</div>
{link_note}
{c}
</div></body></html>"""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(shell)
    print(f"Wrote {out} ({len(shell)} chars) | added-blocks={n_add} removed-blocks={n_del} ins={n_ins} "
          f"del={n_dl} auto={n_auto} equations={n_eq_img}{sym_log} links-removed={len(gone_links)}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(build_redline(sys.argv[1], sys.argv[2]))
