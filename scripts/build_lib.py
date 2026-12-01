#!/usr/bin/env python3
"""Shared, module/course-agnostic builder library (MIDDLE-GROUND standard).

The reusable engine used by build_page.py / attach_refs.py / fetch_images.py. It consumes the three
per-page JSON files you author (spec + build config + refs; see templates/ and the toolkit README).
Format-only helpers so every page matches the standard look:
 - hero header, "What you'll be able to do" box, 3 self-checks, figures
 - dash removal, live-HTML entity normalisation, mockup preview shell
 - a tag/whitespace/entity-tolerant anchor matcher (find_span / apply_replace / apply_insert_after)
 - finalise_figures(): the post-pass that makes EVERY figure centred and EVERY image rounded inline
   (Canvas strips <style>, so it must be inline).
 - Canvas equation images: bitmap equations converted from an explicit `equations` list, and new
   equations written as [[eq: LaTeX]] in spec text (eq_tag / apply_equations; validated by
   scripts/equations.py verify).

TO REUSE ON A NEW COURSE: change the constants below (BASE, EXPORT_REL, CANVAS_HOST) and add the
modules to MODULES. Everything else is content-driven (the per-page JSON), not code.
The page pipeline (apply_page) is shared by the mockup, the full page and the redline, so the review
view always shows exactly what ships; tests/ pins its behaviour.
The exact HTML/colours these helpers emit are shown in templates/features.html.
"""
import re, os, html, json, copy
from urllib.parse import quote as _quote, unquote as _unquote

# --- the course-specific constants (SET THESE ONCE per course) ---------------
# BASE: absolute path to YOUR project folder (created by init_structure.py). No trailing slash.
BASE = "/ABSOLUTE/PATH/TO/your-course-update"                       # <-- EDIT THIS
# EXPORT_REL: relative path FROM a Module-N/mockups/ file TO the offline Canvas export's image
# folder (used by mockups to show retained figures locally). It is three levels up from a mockup
# file, then into the export's viewer/files/. Point it at YOUR export. Only needed for the mockup
# previews; the paste-ready full-pages hotlink live Canvas images and do not use it.
EXPORT_REL = "../../../YOUR-CANVAS-EXPORT-FOLDER/viewer/files/"      # <-- EDIT THIS
# CANVAS_HOST: your institution's Canvas host, as in the browser's address bar. It is used to:
#   - draw equations: equations.py verify asks https://<CANVAS_HOST>/equation_images/... (its cache is kept
#     per host), and the mockups, redlines and equation sheets show them from there;
#   - check equation images: the gate refuses one whose full address names another host;
#   - turn the export's recorded image file ids into live Canvas image URLs (canvasify_imgs), when a full
#     page is built from export HTML.
# The quick-fix mode (equations.py fixsheet / check-pasted) uses this host too, unless fixsheet is given
# --host (never needed at Swinburne).
CANVAS_HOST = "swinburne.instructure.com"                           # <-- EDIT THIS

# --- module registry: one row per fortnight / section you will build ----------
# Fill this AFTER you agree the module mapping (see the toolkit README). One row per deliverable
# folder; `slug` is the working-folder name, `deliver` the human-facing folder. Then run
# `python3 scripts/init_structure.py` to create every folder. Example:
#   MODULES = {
#       "1": {"slug": "module-1", "deliver": "Module-1-Intro"},
#       "2": {"slug": "module-2", "deliver": "Module-2-Foo", "light_touch": ["weeks-3-4-overview"]},
#   }
# light_touch (optional): overview/reflection pages that are not built by the engine, so progress.py
# lists them without counting them as unfinished.
MODULES = {
    # "1": {"slug": "module-1", "deliver": "Module-1-Your-Topic"},
}

def paths(mod):
    """All the folders for a module, keyed by its number (str). Single source of truth."""
    m = MODULES[str(mod)]; slug = m["slug"]; d = f"{BASE}/{m['deliver']}"
    return {
        "slug": slug, "deliver": d,
        "full": f"{d}/full-page", "mock": f"{d}/mockups", "images": f"{d}/new-images",
        "live": f"{BASE}/_live-html/{slug}",
        "work": f"{BASE}/_work/{slug}",
        "specs": f"{BASE}/_work/specs/{slug}",
        "refs": f"{BASE}/_work/{slug}/refs",
        "imgmeta": f"{BASE}/_work/{slug}/images",
    }

def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

IMG_STYLE = ("max-width: 100%; max-height: 400px; width: auto; height: auto; "
             "display: block; margin: 14px auto; border-radius: 6px;")

# --- live-HTML entity normalisation (so plain-text anchors match) -------------
_ENT = [("&rsquo;", "’"), ("&lsquo;", "‘"), ("&ldquo;", "“"),
        ("&rdquo;", "”"), ("&hellip;", "…"), ("&deg;", "°"),
        ("&times;", "×"), ("&nbsp;", " ")]

def normalise_entities(c):
    for ent, ch in _ENT:
        c = c.replace(ent, ch)
    return c

# --- tag/whitespace-tolerant anchoring ---------------------------------------
# unify curly/straight quotes so a curly-apostrophe anchor matches straight source (and vice-versa)
_QUOTE_MAP = {'’': "'", '‘': "'", '“': '"', '”': '"', '–': '-', '—': '-', '‑': '-', '‒': '-', '−': '-'}
def _uq(s):
    return s.translate(str.maketrans(_QUOTE_MAP))

# A whole tag, honouring quoted attribute values, so a '>' or markup inside an attribute (the old SAO
# CMS left raw <ins> inside some equation alts) does not end the tag early. Only quotes that open an
# attribute value (after '=') count, so an apostrophe in an HTML comment cannot swallow the page; a
# tag this cannot read falls back to "up to the next '>'".
_TAG_SPAN = re.compile(r'<(?:[^>"\'=]|=\s*"[^"]*"|=\s*\'[^\']*\'|=)*>')

def _tag_end(raw, i):
    m = _TAG_SPAN.match(raw, i)
    return m.end() - 1 if m else raw.find('>', i)

def _norm_index(raw):
    """Return (text, ridx, rend): a tag-free, entity-decoded, whitespace-collapsed
    view of raw HTML, plus per-char raw start/end offsets so a match in `text`
    maps back to an exact raw span. Lets a plain-text anchor match raw HTML even
    when tags (glossary links) or newlines/indentation sit inside it."""
    out = []; ridx = []; rend = []
    i, n = 0, len(raw)
    prev_space = False
    while i < n:
        ch = raw[i]
        if ch == '<':                       # skip a tag (whitespace on both sides of it still collapses,
            j = _tag_end(raw, i)            # so "map <img /> of" reads "map of", as a person would type it)
            j = n - 1 if j == -1 else j
            i = j + 1; continue
        if ch == '&':                       # decode an entity
            m = re.match(r'&(#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);', raw[i:])
            if m:
                ent = m.group(0); dec = _uq(html.unescape(ent))
                for c in dec:
                    if c.isspace():
                        if not prev_space:
                            out.append(' '); ridx.append(i); rend.append(i + len(ent)); prev_space = True
                    else:
                        out.append(c); ridx.append(i); rend.append(i + len(ent)); prev_space = False
                i += len(ent); continue
        if ch.isspace():
            if not prev_space:
                out.append(' '); ridx.append(i); rend.append(i + 1); prev_space = True
            i += 1; continue
        out.append(_uq(ch)); ridx.append(i); rend.append(i + 1); prev_space = False
        i += 1
    return ''.join(out), ridx, rend

def _norm_query(q):
    q = html.unescape(q)                 # decode ALL entities, matching _norm_index
    q = re.sub(r'<!--.*?-->', '', q, flags=re.S)   # comments (incl. redline placeholders) are not text
    q = re.sub(r'<[^>]+>', ' ', q)
    return _uq(re.sub(r'\s+', ' ', q).strip())

def find_span(raw, anchor):
    """Return (raw_start, raw_end, count) for `anchor` located tolerantly in raw.
    count is the number of matches (1 = good, 0 = missing, >1 = ambiguous)."""
    text, ridx, rend = _norm_index(raw)
    q = _norm_query(anchor)
    if not q:
        return (None, None, 0)
    count = text.count(q)
    if count != 1:
        return (None, None, count)
    a = text.index(q); b = a + len(q)
    return (ridx[a], rend[b - 1], 1)

def _expand_over_link(c, s, e):
    """If the match starts or ends partway inside a glossary <a ...>...</a>, extend the span to
    cover the whole <a> element, so replacing it never orphans an opening or closing </a>."""
    oa = c.rfind('<a ', 0, s); ca = c.rfind('</a>', 0, s)
    if oa != -1 and oa > ca:                 # s is inside an <a>...</a>
        s = oa
    oa2 = c.rfind('<a ', 0, e); ca2 = c.rfind('</a>', 0, e)
    if oa2 != -1 and oa2 > ca2:              # e is inside an <a>...</a>
        nc = c.find('</a>', e)
        if nc != -1:
            e = nc + len('</a>')
    return s, e

def locate_replace(raw, anchor):
    """Where an `outdated` quote sits: (start, end, count), widened over any glossary link it cuts."""
    s, e, cnt = find_span(raw, anchor)
    if cnt != 1:
        return (None, None, cnt)
    s, e = _expand_over_link(raw, s, e)
    return (s, e, 1)

_VOID = {'br', 'img', 'hr', 'wbr', 'input', 'meta', 'link', 'source', 'col', 'area', 'embed', 'track', 'param'}
_BLOCK_TAG = re.compile(r'</?(?:p|li|ul|ol|div|h[1-6]|table|thead|tbody|tr|td|th|figure|figcaption|'
                        r'blockquote|details|summary|dl|dt|dd|section|pre)\b', re.I)
_TAG = re.compile(r'<(/?)([a-zA-Z][\w-]*)\b[^>]*?(/?)>')

def _unbalanced(span):
    """(closers whose opener is before the span, openers whose closer is after it), as tag names."""
    opens, stray = [], []
    for m in _TAG.finditer(span):
        closing, name, selfclose = m.group(1), m.group(2).lower(), m.group(3)
        if selfclose or name in _VOID:
            continue
        if not closing:
            opens.append(name)
        elif opens and opens[-1] == name:
            opens.pop()
        else:
            stray.append(name)
    return stray, opens

def _pull_edge_tags(raw, s, e):
    """Widen [s, e) over formatting tags cut in half at its edges ("The <em>Juno</em> probe" quoted from
    "Juno"), but only when the partner tag sits directly against the edge. Returns (s, e, taken), or
    None when a partner is further away (replacing would orphan it)."""
    stray, opens = _unbalanced(raw[s:e])
    taken = []
    for name in reversed(stray):                 # their openers must sit immediately before s
        m = re.search(r'<' + name + r'\b[^>]*>$', raw[:s], re.I)
        if not m:
            return None
        s = m.start(); taken.append(name)
    for name in reversed(opens):                 # their closers must sit immediately after e
        m = re.match(r'</' + name + r'>', raw[e:], re.I)
        if not m:
            return None
        e += m.end(); taken.append(name)
    return s, e, taken

def _word_hits(s, text):
    """(start, end) of each whole-word occurrence of text in s, ignoring anything inside a tag. Curly
    and straight quotes count as the same (one character each, so offsets stay valid)."""
    s, text = _uq(s), _uq(text)
    tags = [(m.start(), m.end()) for m in re.finditer(r'<[^>]+>', s)]
    return [(m.start(), m.end()) for m in re.finditer(r'(?<!\w)' + re.escape(text) + r'(?!\w)', s)
            if not any(a <= m.start() < b for a, b in tags)]

def plan_replace(raw, quote, fix, drop_links=False, drop_formatting=False, drop_images=False):
    """Locate an `outdated` quote and make its replacement safe for the markup around it.
    Returns (s, e, new, count, problem, notes):
      count   matches of the quote (anything but 1 is reported as missing/ambiguous);
      problem why the edit is refused (None = go ahead), always with a way forward;
      notes   info lines (a link carried over into the fix, formatting the fix drops).
    A link inside the quote is carried over when the fix has no <a> of its own: the original <a ...>
    is wrapped back around the same mention of the link text in the fix, provided the fix mentions it
    exactly as often as the quote does. Anything else is refused, printing the link HTML to paste into
    the fix; "drop_links": true drops links and footnote markers on purpose.
    A superscript or subscript in the quote (10<sup>8</sup>, CO<sub>2</sub>) must appear as HTML in the
    fix too, since losing it changes the meaning ("108"); bold/italic the fix drops is noted by word.
    "drop_formatting": true accepts losing formatting.
    An image inside the quote (an equation, say) is refused unless the fix keeps as many images (e.g.
    written as [[eq: LaTeX]]); "drop_images": true drops images on purpose. Dropping a linked image needs
    both flags, and both refusals say so."""
    s, e, cnt = locate_replace(raw, quote)
    if cnt != 1:
        return None, None, fix, cnt, None, []
    if _BLOCK_TAG.search(raw[s:e]):
        return s, e, fix, 1, "the quote crosses a paragraph/list boundary; use a `raw` edit", []
    pulled = _pull_edge_tags(raw, s, e)
    if pulled is None:
        return s, e, fix, 1, ("the quote starts or ends inside formatting (e.g. <em>) whose other half "
                              "is not at its edge; quote the whole formatted phrase or use a `raw` edit"), []
    s, e, _ = pulled
    span, new, notes = raw[s:e], fix, []
    footnote = re.compile(r'<sup\b[^>]*>(?:(?!</sup>).)*<a\b|class="footnote"', re.S | re.I)
    if not drop_links and footnote.search(span):
        return s, e, fix, 1, "the quote contains a footnote marker; keep it out of the quote (or set drop_links: true)", notes
    imgs = list(IMG_TAG.finditer(span))
    if imgs and not drop_images and len(re.findall(r'<img\b', fix, re.I)) < len(imgs):
        first = imgs[0]
        oa, ca = span.rfind('<a ', 0, first.start()), span.rfind('</a>', 0, first.start())
        linked = oa != -1 and oa > ca
        return s, e, fix, 1, (f"the quote contains {'an image link' if linked else 'an image'} {first.group(0)[:80]}; "
                              f"keep it out of the quote, write an equation into the fix as [[eq: LaTeX]], or set "
                              f"drop_images: true" + (" and drop_links: true" if linked else "")), notes
    if not drop_formatting:
        for name in ("sup", "sub"):              # meaning-bearing: 10<sup>8</sup> must not become "108"
            for el in re.finditer(r'<' + name + r'\b[^>]*>(.*?)</' + name + r'>', span, re.S | re.I):
                if footnote.search(el.group(0)) or re.search(r'<' + name + r'\b', fix, re.I):
                    continue
                return s, e, fix, 1, (f"the quote contains {el.group(0)} and the fix has no <{name}>; write it "
                                      f"into the fix as HTML (or set drop_formatting: true)"), notes
        if re.search(r'<br\b', span, re.I) and not re.search(r'<br\b', fix, re.I):
            notes.append(f"the fix drops a line break (<br />) from: {quote[:50]}")
        for el in re.finditer(r'<(strong|em|b|i|u)\b[^>]*>(.*?)</\1>', span, re.S | re.I):
            if not re.search(r'<' + el.group(1) + r'\b', fix, re.I):
                words = html.unescape(re.sub(r'<[^>]+>', '', el.group(2))).strip()
                notes.append(f"the fix drops <{el.group(1).lower()}> on \"{words[:40]}\" in: {quote[:50]}")
    if drop_links:
        return s, e, new, 1, None, notes
    if '<a' in fix:
        return s, e, new, 1, None, notes         # the author wrote the link HTML into the fix themselves
    # Carry each link over onto the same word in the fix. That is only certain when the word is mentioned
    # as often in the fix as in the quote (then the k-th mention keeps the link); if a mention was added
    # or removed, the edit is refused rather than guessing (real pages showed a guess moving a link to
    # another mention). Positions are planned on the fix's own text, so a word is never matched inside a
    # tag or a link inserted a moment earlier.
    targets, empty = [], []
    for m in re.finditer(r'(<a\b[^>]*>)(.*?)</a>', span, re.S | re.I):
        text = html.unescape(re.sub(r'<[^>]+>', '', m.group(2))).strip()
        if not text:
            if re.search(r'<img\b', m.group(2), re.I):
                return s, e, fix, 1, (f"the quote contains an image link {m.group(0)[:80]}; keep it out of the "
                                      f"quote (or set drop_links: true" +
                                      (" as well as drop_images: true)" if drop_images else ")")), notes
            empty.append(m.group(0))                 # an invisible anchor/button: keep it as-is
            continue
        in_quote = _word_hits(html.unescape(span), text) if text else []
        in_fix = _word_hits(fix, text) if text else []
        k = sum(1 for a, _ in _word_hits(html.unescape(span[:m.start()]), text)) if text else 0
        if in_fix and len(in_fix) == len(in_quote):    # same number of mentions: the same one keeps the link
            target = in_fix[k]
        else:
            return s, e, fix, 1, (f"the quote contains the link {m.group(0)}{m.group(2)}</a> and the fix has "
                                  f"its text {len(in_fix)} times (the quote {len(in_quote)}); put the link HTML "
                                  f"into the fix (or set drop_links: true)"), notes
        if any(t[0] == target[0] for t in targets):
            return s, e, fix, 1, (f"two links in the quote map onto the same word \"{text}\" in the fix; put "
                                  f"the link HTML into the fix (or set drop_links: true)"), notes
        targets.append((target[0], target[1], m.group(1), text))
    for a, b, tag, text in sorted(targets, reverse=True):
        new = new[:a] + tag + new[a:b] + '</a>' + new[b:]
    notes.extend(f"kept the link on \"{t[3]}\" in: {fix[:50]}" for t in targets)
    if empty:
        new = "".join(empty) + new
        notes.append(f"kept {len(empty)} empty link(s) (anchors/buttons) at the start of: {fix[:50]}")
    return s, e, new, 1, None, notes

def apply_replace(raw, anchor, new, report):
    s, e, new, cnt, problem, _ = plan_replace(raw, anchor, new)
    if cnt != 1 or problem:
        report.append((anchor[:60] + (f"  REFUSED: {problem}" if problem else ""), cnt)); return raw
    return raw[:s] + new + raw[e:]

def _block_safe_pos(c, e):
    """If offset e sits inside a <p>...</p> (e.g. the anchor ended inside a glossary
    <a> link), return the position just after that paragraph's </p>, so a block-level
    insertion never lands inside an inline tag. Otherwise return e unchanged."""
    opens = [m.start() for m in re.finditer(r'<p[ >]', c[:e])]
    closes = [m.start() for m in re.finditer(r'</p>', c[:e])]
    inside = opens and (not closes or opens[-1] > closes[-1])
    if inside:
        nxt = c.find('</p>', e)
        if nxt != -1 and (nxt - e) < 2600:      # advance to the paragraph end even for long paragraphs
            return nxt + len('</p>')
    return e

def locate_after(raw, anchor, block=True):
    """Where a block goes 'after the paragraph containing anchor': (pos, count)."""
    s, e, cnt = find_span(raw, anchor)
    if cnt != 1:
        return (None, cnt)
    return (_block_safe_pos(raw, e) if block else e, 1)

def apply_insert_after(raw, anchor, addition, report, block=True):
    pos, cnt = locate_after(raw, anchor, block)
    if cnt != 1:
        report.append((anchor[:60], cnt)); return raw
    return raw[:pos] + addition + raw[pos:]

# --- figures ------------------------------------------------------------------
def fig_html(fig, mode):
    """A new or swapped figure from a build-config entry. Openly-licensed (PD/CC) images hotlink their
    verified URL in every mode. Copyright images used under Australia's educational statutory licence
    must be SELF-HOSTED: the full page gets a REPLACE_AFTER_UPLOAD placeholder (upload the file in
    new-images/ to Canvas Files and swap the src) and the previews point at the downloaded local copy.
    The mockup tags new images with data-new so its preview rings them."""
    newmark = ' data-new="1"' if mode == "mockup" else ''
    if fig.get("hotlinkable", True):
        src = fig["url"]
    else:
        src = "REPLACE_AFTER_UPLOAD" if mode == "fullpage" else f"../new-images/{fig['filename']}"
    return (f'<figure style="text-align: center;"><img{newmark} src="{src}" alt="{fig["alt"]}" '
            f'loading="lazy" style="{IMG_STYLE}" />\n'
            f'<figcaption><sup>{fig["caption"]}</sup><br /><sup>Credit: {fig["credit"]}</sup></figcaption>\n</figure>')

# --- hero ---------------------------------------------------------------------
def hero(section, title, hook, hero_bg, hero_credit, module="Module 5", bg_pos="center", hid="1"):
    """The hero banner. hid is the title heading's id (carried over from the heading it replaces so
    in-page anchors keep working); None writes no id."""
    id_attr = f' id="{hid}"' if hid else ''
    return (
        '<div style="background-color: #0b1a28; background-image: linear-gradient('
        'rgba(8,18,30,0.42), rgba(8,18,30,0.72)), url(\'' + hero_bg + '\'); '
        'background-size: cover; background-position: ' + bg_pos + '; border-radius: 10px; '
        'padding: 46px 26px; color: #ffffff; text-align: center;">\n'
        '<p style="margin: 0 0 6px; font-size: 12px; letter-spacing: 0.14em; text-transform: '
        'uppercase; color: #ffd75e; font-weight: 700;">' + module + ' &middot; ' + section + '</p>\n'
        '<h2' + id_attr + ' style="color: #ffffff; margin: 0 0 8px; border: none;">' + title + '</h2>\n'
        '<p style="margin: 0 auto; max-width: 560px; color: #e8eef4;">' + hook + '</p>\n</div>\n'
        '<p style="font-size: 11px; color: #8a94a3; text-align: right; margin: 3px 0 0;">'
        + hero_credit + '</p>')

# --- pedagogy boxes -----------------------------------------------------------
def objectives_box(objectives):
    lis = "".join(f"<li>{o}</li>\n" for o in objectives)
    return ('<div style="border-left: 4px solid #e6a817; background: #fbf7ec; padding: 2px 18px 10px; '
            'margin: 18px 0; border-radius: 6px;">\n'
            '<h3 style="margin-top: 14px;">What you&rsquo;ll be able to do</h3>\n<ul>\n'
            + lis + '</ul>\n</div>')

def _q(n, ques, ans):
    return ('<details style="border: 1px solid #ddd; border-radius: 6px; padding: 8px 14px; '
            'margin: 10px 0;">\n'
            f'<summary style="cursor: pointer;"><strong>{n}. {ques}</strong></summary>\n'
            f'<p>{ans}</p>\n</details>')

def selfcheck_block(self_checks):
    body = "\n".join(_q(i + 1, s["q"], s["a"]) for i, s in enumerate(self_checks))
    return '<h2>Check your understanding</h2>\n' + body + '\n<hr />'

# --- insertion helpers --------------------------------------------------------
# The page's opening title heading and the figure right under it (if any). Tolerates an optional stray
# leading empty paragraph (e.g. <p>&nbsp;</p>) before the title (some pages have one) and attributes
# on the figure (live Canvas HTML often has them where the export has none).
HERO_RE = re.compile(r'\A\s*(?:<p>(?:&nbsp;|\s)*</p>\s*)?(<h2\b([^>]*)>((?:(?!</h2>).)*?)</h2>)'
                     r'(\s*<figure\b[^>]*>.*?</figure>)?', re.S)
HERO_MODES = ("title+figure", "title", "prepend")

class HeroPlan:
    """Where the hero goes. mode is one of HERO_MODES:
      "title+figure"  the opening title heading and the figure under it are replaced by the hero
                      (unless keep_top_figure, which keeps the figure under the hero);
      "title"         the opening title heading is replaced (no figure follows it);
      "prepend"       the page does not open with its title, so the hero goes above everything.
    start/heading_end/end are offsets into the page; hid is the replaced heading's id (or None)."""
    def __init__(self, mode, start=0, heading_end=0, end=0, hid=None, figure=""):
        self.mode, self.start, self.heading_end, self.end = mode, start, heading_end, end
        self.hid, self.figure = hid, figure

def find_hero(c, title=None):
    """Plan the hero for page c. An opening <h2> with a figure right under it is the title block (the
    original rule). Without a figure, the <h2> counts as the title only if it carries id="1"/"index"
    or reads exactly as the hero title, so a real first section heading ("Introduction") is kept."""
    m = HERO_RE.search(c)
    if not m:
        return HeroPlan("prepend")
    idm = re.search(r'\bid="([^"]*)"', m.group(2))
    hid = idm.group(1) if idm else None
    if m.group(4):
        return HeroPlan("title+figure", m.start(), m.end(1), m.end(), hid, m.group(4))
    if hid in ("1", "index") or (title and _norm_query(m.group(3)) == _norm_query(title)):
        return HeroPlan("title", m.start(), m.end(1), m.end(1), hid)
    return HeroPlan("prepend")

# build_redline.py marks where each edit was made with these comments (absent from real builds); the
# few lookups that are not already tag-tolerant accept them so the redline places edits identically.
SENTINEL = r'<!--rl:\d+:(?:ins|end)-->'

def find_objectives_pos(c):
    """Offset just after the page's intro list, where the objectives box goes (None if not found).
    Intro list is "...we will <optional verb phrase>[:]</p><ul>...</ul>" or "...These include:</p>
    <ul>...</ul>". Tolerant of no verb after "will" (some courses' pages say "In particular, we will:</p>
    <ul>") and of intervening tags, since [^<\n] stops at the first tag so an early trigger word
    inside a tagged sentence can't false-match."""
    m = re.search(r'((?:will|include)\b(?:[^<\n]|' + SENTINEL + r'){0,80}?</p>(?:\s|' + SENTINEL
                  + r')*<[uo]l\b[^>]*>.*?</[uo]l>)', c, re.S)
    return m.end() if m else None

def insert_objectives(c, box):
    pos = find_objectives_pos(c)
    if pos is None:
        return c, False
    return c[:pos] + "\n" + box + c[pos:], True

def find_heading_end(c, text):
    """Raw offset just after the </hN> of the heading whose text equals `text`.
    Returns None if zero or more than one heading matches (avoids the ambiguity
    of a heading phrase that also appears in body prose)."""
    tgt = _norm_query(text)
    ends = [m.end() for m in re.finditer(r'<h([1-6])[^>]*>(.*?)</h\1>', c, re.S)
            if _norm_query(m.group(2)) == tgt]
    return ends[0] if len(ends) == 1 else None

def find_selfcheck_pos(c, before_heading=None):
    """Offset where the self-check block goes (None if not found). Preferred: immediately before a
    named heading (some courses' pages have no closing "Summary"; the self-checks go at the end of the
    teaching content, e.g. before "Overview"). Fallback: before the last "Summary"."""
    if before_heading:
        tgt = _norm_query(before_heading)
        for m in re.finditer(r'<h([1-6])[^>]*>(.*?)</h\1>', c, re.S):
            if _norm_query(m.group(2)) == tgt:
                return m.start()
        return None
    ms = list(re.finditer(r'<h2[^>]*>Summary</h2>', c))
    return ms[-1].start() if ms else None

def insert_selfcheck(c, block, before_heading=None):
    pos = find_selfcheck_pos(c, before_heading)
    if pos is None:
        return c, False
    return c[:pos] + block + "\n" + c[pos:], True

# --- final formatting pass (matches shipped Module-4) -------------------------
def finalise_figures(c):
    """Centre every figure and round every image, inline (Canvas-safe)."""
    # add text-align:center to figures that have no style attribute yet
    c = re.sub(r'<figure>(?!\s*<[^>]*style=)', '<figure style="text-align: center;">', c)
    c = c.replace('<figure>', '<figure style="text-align: center;">')
    # add border-radius to <img> tags that don't already carry a style attribute (equation images are
    # rendered maths, not pictures, so they are left exactly as the Canvas editor writes them)
    def _round(m):
        tag = m.group(0)
        if 'style=' in tag or 'equation_image' in tag:
            return tag
        return tag[:-2] + ' style="border-radius: 6px;" />' if tag.endswith('/>') else tag[:-1] + ' style="border-radius: 6px;">'
    c = IMG_TAG.sub(_round, c)
    return c

# --- mechanical output cleanups (retained-content defect classes; each idempotent + preventive) ----
# These run at finalise so they fix a defect wherever it originates (live HTML, spec or config). Added
# after a real course's gate run surfaced these classes; they auto-fix what we used to hand-fix.
def secure_img_srcs(c):
    """Upgrade http:// image srcs to https://. Canvas blocks mixed content, so an http image is
    already broken on the live page; https is strictly safer."""
    return re.sub(r'(<img\b[^>]*\bsrc=")http://', r'\1https://', c)

def fix_decorative_alt(c):
    """An <img> carrying real alt text must not also be flagged data-decorative="true" — that flag
    tells assistive tech to skip the image, silencing the alt. Drop the flag where alt is non-empty."""
    def repl(m):
        tag = m.group(0)
        if 'data-decorative="true"' in tag and re.search(r'\balt="[^"]+"', tag):
            return re.sub(r'\s*data-decorative="true"', '', tag)
        return tag
    return IMG_TAG.sub(repl, c)

def strip_highlight(c):
    """Remove the orange slide-era highlight (background-color:#ffcc99) left on inline spans; the
    text stays, only the leftover presentation is dropped."""
    return re.sub(r'\s*background-color:\s*#ffcc99;?', '', c, flags=re.I)

def dedupe_ids(c):
    """Make duplicate element ids unique. A repeated id is invalid HTML and breaks Canvas in-page
    anchors (the browser only honours the first), so keep the first and suffix later ones id-2, id-3.
    Safe because a duplicate id was never a working distinct anchor target anyway."""
    seen = {}
    def repl(m):
        ws, val = m.group(1), m.group(2)
        seen[val] = seen.get(val, 0) + 1
        return m.group(0) if seen[val] == 1 else f'{ws}id="{val}-{seen[val]}"'
    return re.sub(r'(\s)id="([^"]+)"', repl, c)

_DASH = '[–—]'
# units a numeric range may carry before its dash ("0.8 AU–1.1 AU", "20–30 °C"). An explicit list on
# purpose: generic letters would turn "Apollo 11 landed – 1969" into a range.
_RANGE_UNIT = (r'(?:Ga|Ma|Gyr|Myr|kyr|yr|km|cm|mm|nm|[µμ]m|&micro;m|m|K|AU|au|pc|kpc|Mpc|Gpc|ly|'
               r'(?:°|&deg;)[CF]?|%|per\s+cent|eV|keV|MeV|GeV|Hz|kHz|MHz|GHz)')
_URL_ATTR = re.compile(r'''(\b(?:href|src|srcset|data-api-endpoint|poster)=)(["'])(.*?)\2|(url\(\s*['"]?)([^'")]*)''', re.S)

def canon_dashes(c):
    """Every spelling of an en/em dash (named or numeric entity, figure dash, horizontal bar) -> the
    plain character, and non-breaking hyphens -> '-', so one set of rules (and one count) covers all."""
    c = re.sub(r'&(?:ndash|#0*8211|#[xX]0*2013);', '–', c)
    c = re.sub(r'&(?:mdash|#0*8212|#[xX]0*2014);', '—', c)
    c = re.sub(r'&(?:#0*8209|#[xX]0*2011);', '-', c)
    return c.replace('‑', '-').replace('‒', '–').replace('―', '—')

def count_dashes(c):
    """How many en/em dashes (in any spelling) remain. Used by the build's assertion and gate.py."""
    return len(re.findall(_DASH, canon_dashes(c)))

def _encode_url_dashes(c):
    """A dash inside a URL is part of an address (a Wikimedia file name, say), not punctuation: percent-
    encode it, which browsers treat as the same address, so the text rules below never rewrite it."""
    def enc(v):
        return v.replace('–', '%E2%80%93').replace('—', '%E2%80%94')
    def repl(m):
        if m.group(1):
            return m.group(1) + m.group(2) + enc(m.group(3)) + m.group(2)
        return m.group(4) + enc(m.group(5))
    return _URL_ATTR.sub(repl, c)

def _sup_dashes(m):
    """Inside a short superscript (an exponent or ion charge, at most 6 visible characters) a dash is
    a minus sign, except between two digits, where it is a footnote range ("1-3"). Longer superscripts
    are text set small (the engine wraps captions and credits in <sup>), so they get the normal rules."""
    inner = m.group(2)
    if len(html.unescape(re.sub(r'<[^>]+>', '', inner)).strip()) > 6:
        return m.group(0)
    inner = re.sub(r'(?<=\d)' + _DASH + r'(?=\d)', '-', inner)
    inner = re.sub(_DASH, '&minus;', inner)
    return m.group(1) + inner + m.group(3)

def strip_dashes(c):
    """House style allows no em/en dashes. In order: URLs keep theirs (percent-encoded); a dash in a
    short superscript is a minus; a dash between numbers is a range (" to "); a dash right before a
    number is a minus ("–145 °C"); an unspaced en dash inside a compound is a hyphen
    ("Hertzsprung-Russell"); a dash opening a line or block is dropped; any other dash becomes a comma."""
    c = _encode_url_dashes(canon_dashes(c))
    c = re.sub(r'(<sup(?![^>]*footnote)[^>]*>)(.*?)(</sup>)', _sup_dashes, c, flags=re.S)
    c = re.sub(r'(\d[\d.,]*(?:</su[pb]>)?(?:\s*' + _RANGE_UNIT + r'(?:</su[pb]>)?)?)\s*' + _DASH + r'\s*(?=\d)',
               r'\1 to ', c)
    c = re.sub(r'(?:^|(?<=[\s(\[>~=≈]))' + _DASH + r'(?=\d)', '&minus;', c, flags=re.M)
    c = re.sub(r'(?<=[^\W_])–(?=[^\W_])', '-', c)
    c = re.sub(r'(<(?:br|p|li|td|th|dd|dt|div|figcaption|h[1-6])\b[^>]*>)\s*' + _DASH + r'\s*', r'\1', c)
    c = re.sub(r'\s*' + _DASH + r'\s*', ', ', c)
    # a dash used as a leading bullet ("<br />- text") must not leave "<br />, text"
    c = re.sub(r'(<br\s*/?>)\s*,\s+', r'\1', c)
    return c

# American -> British/Australian spelling, applied only to TEXT, opt-in per page via the spec's
# "uk_spelling": true. Whole words, case-specific. Extend the lists below for new cases.
#
# _UK_BOTH: converted in lower case AND Capitalised (sentence-initial) form.
_UK_BOTH = [
    ("sulfur", "sulphur"), ("sulfurous", "sulphurous"), ("sulfuric", "sulphuric"),
    ("sulfate", "sulphate"), ("sulfates", "sulphates"), ("sulfide", "sulphide"), ("sulfides", "sulphides"),
    ("aluminum", "aluminium"), ("paleosol", "palaeosol"), ("paleosols", "palaeosols"),
    ("favor", "favour"), ("favors", "favours"), ("favored", "favoured"), ("favoring", "favouring"),
    ("favorable", "favourable"), ("favorably", "favourably"), ("favorite", "favourite"), ("favorites", "favourites"),
    ("skeptical", "sceptical"), ("skeptic", "sceptic"), ("skeptics", "sceptics"), ("skepticism", "scepticism"),
    ("color", "colour"), ("colors", "colours"), ("colored", "coloured"), ("coloring", "colouring"),
    ("colorful", "colourful"), ("colorless", "colourless"), ("coloration", "colouration"),
    ("vapor", "vapour"), ("vapors", "vapours"),
    ("behavior", "behaviour"), ("behaviors", "behaviours"), ("behavioral", "behavioural"),
    ("flavor", "flavour"), ("flavors", "flavours"), ("odor", "odour"), ("odors", "odours"),
    ("neighbor", "neighbour"), ("neighbors", "neighbours"), ("neighboring", "neighbouring"),
    ("neighborhood", "neighbourhood"), ("neighborhoods", "neighbourhoods"),
    ("maneuver", "manoeuvre"), ("maneuvers", "manoeuvres"), ("maneuvered", "manoeuvred"),
    ("maneuvering", "manoeuvring"), ("artifact", "artefact"), ("artifacts", "artefacts"),
    ("aging", "ageing"), ("acknowledgment", "acknowledgement"), ("acknowledgments", "acknowledgements"),
    ("judgment", "judgement"), ("judgments", "judgements"),
    ("analyze", "analyse"), ("analyzes", "analyses"), ("analyzed", "analysed"), ("analyzing", "analysing"),
    ("vapourise", "vaporise"), ("vapourize", "vaporise"),
]
# -ize verbs -> -ise, in every form (-ize, -izes, -ized, -izing, -ization, -izations).
for _stem in ("civil", "real", "recogn", "character", "summar", "emphas", "minim", "maxim", "util",
              "categor", "crystall", "hypothes", "polar", "ion", "magnet", "vapor", "stabil", "neutral",
              "optim", "colon", "mineral", "metabol", "synthes", "fossil", "steril", "organ", "standard",
              "normal", "visual", "theor", "ideal", "general", "special", "oxid", "random", "parameter"):
    for _us, _uk in (("ize", "ise"), ("izes", "ises"), ("ized", "ised"), ("izing", "ising"),
                     ("ization", "isation"), ("izations", "isations")):
        _UK_BOTH.append((_stem + _us, _stem + _uk))
# _UK_LOWER: converted in lower case only, because the Capitalised US form also names things that keep
# their spelling (Goddard Space Flight Center, World Health Organization, NASA's Scientific
# Visualization Studio, Department of Defense, Pearl Harbor). Capitalised hits are left alone and
# reported so a person can check them.
_UK_LOWER = [
    ("center", "centre"), ("centers", "centres"), ("centered", "centred"), ("centering", "centring"),
    ("epicenter", "epicentre"), ("organization", "organisation"), ("organizations", "organisations"),
    ("visualization", "visualisation"), ("visualizations", "visualisations"),
    ("labor", "labour"), ("harbor", "harbour"), ("defense", "defence"), ("offense", "offence"),
    ("endeavor", "endeavour"), ("honor", "honour"), ("honors", "honours"), ("tumor", "tumour"),
    ("tumors", "tumours"), ("humor", "humour"), ("rumor", "rumour"),
    ("catalog", "catalogue"), ("catalogs", "catalogues"), ("cataloged", "catalogued"),
    ("cataloging", "cataloguing"), ("analog", "analogue"), ("analogs", "analogues"),
    ("gray", "grey"), ("grays", "greys"), ("grayish", "greyish"), ("grayscale", "greyscale"),
    ("fiber", "fibre"), ("fibers", "fibres"), ("liter", "litre"), ("liters", "litres"),
    ("kilometer", "kilometre"), ("kilometers", "kilometres"), ("centimeter", "centimetre"),
    ("centimeters", "centimetres"), ("millimeter", "millimetre"), ("millimeters", "millimetres"),
    ("nanometer", "nanometre"), ("nanometers", "nanometres"), ("theater", "theatre"),
    ("modeling", "modelling"), ("modeled", "modelled"), ("modeler", "modeller"), ("modelers", "modellers"),
    ("traveled", "travelled"), ("traveling", "travelling"), ("traveler", "traveller"), ("travelers", "travellers"),
    ("labeled", "labelled"), ("labeling", "labelling"), ("canceled", "cancelled"), ("canceling", "cancelling"),
    ("fueled", "fuelled"), ("fueling", "fuelling"), ("signaled", "signalled"), ("signaling", "signalling"),
    ("totaled", "totalled"), ("leveled", "levelled"),
    ("paleontology", "palaeontology"), ("paleontologist", "palaeontologist"),
    ("paleontologists", "palaeontologists"), ("paleoclimate", "palaeoclimate"),
    ("hemoglobin", "haemoglobin"), ("anemia", "anaemia"),
    ("mold", "mould"), ("molds", "moulds"), ("molded", "moulded"), ("moldy", "mouldy"),
    ("toward", "towards"), ("afterward", "afterwards"),
]
# Deliberately NOT converted: meter/meters (a light meter is not a metre), micrometer (also an
# instrument), program (correct British for software), disk/disc, practice/license (noun/verb split),
# percent, and geological era names (Paleozoic etc., often kept as published).
_UK_SPELLING = ([(a, b) for a, b in _UK_BOTH]
                + [(a.capitalize(), b.capitalize()) for a, b in _UK_BOTH if a not in dict(_UK_LOWER)]
                + list(_UK_LOWER))
_UK_SKIP_CAPS = {a.capitalize() for a, _ in _UK_LOWER}
_GRAY_UNIT = {"gray", "grays"}               # after a number, "gray" is the SI unit of absorbed dose

# References sections (cited titles keep their published spelling) and <code>/<pre> are never touched.
_SPELL_PROTECT = re.compile(r'<h([23])[^>]*>\s*References\s*</h\1>.*?(?=<h[1-3]\b|\Z)|<(code|pre)\b.*?</\2>',
                            re.S | re.I)
_spell_cache = {}

def normalise_spelling(c, pairs=None, skipped=None):
    """American -> British/Australian spelling in TEXT only: never inside a tag or attribute, a URL,
    <code>/<pre>, or a References section. One regex pass over whole words. Capitalised US forms
    that may be proper names are left alone and appended to `skipped` (if given)."""
    table = dict(_UK_SPELLING if pairs is None else pairs)
    key = tuple(sorted(table))
    if key not in _spell_cache:
        words = sorted(set(table) | _UK_SKIP_CAPS, key=len, reverse=True)
        _spell_cache[key] = re.compile(r'\b(' + '|'.join(map(re.escape, words)) + r')\b')
    pat = _spell_cache[key]

    def words(seg):
        def repl(m):
            w = m.group(1)
            if w not in table:
                if skipped is not None:
                    skipped.append(w)
                return w
            if w in _GRAY_UNIT and re.search(r'\d\s*$', seg[:m.start()]):
                return w
            return table[w]
        return pat.sub(repl, seg)

    def text(chunk):
        parts = re.split(r'(<[^>]+>)', chunk)       # odd indices are tags: leave them untouched
        for i in range(0, len(parts), 2):
            bits = re.split(r'((?:https?://|www\.)[^\s<]+)', parts[i])   # odd indices are URLs
            for j in range(0, len(bits), 2):
                bits[j] = words(bits[j])
            parts[i] = ''.join(bits)
        return ''.join(parts)

    out, last = [], 0
    for m in _SPELL_PROTECT.finditer(c):
        out.append(text(c[last:m.start()])); out.append(m.group(0)); last = m.end()
    out.append(text(c[last:]))
    return ''.join(out)

def localise_footnotes(c):
    """Repoint legacy footnote back-links that href out to the retired Swinburne SAO CMS
    (`.../cms/sao/...#fn<id>`) to the matching on-page anchor `#fn<id>`, so footnote numbers
    jump within the Canvas page instead of navigating off to a dead/wrong external site.
    Only rewrites when the target id actually exists on the page (else leaves the link alone)."""
    # first, repoint markers whose target footnote id IS on the page to the on-page anchor
    def repl(m):
        frag = m.group(2)
        return f'href="#{frag}"' if f'id="{frag}"' in c else m.group(0)
    c = re.sub(r'href="(https?://[^"]*cms/sao/[^"]*#(fn[^"]*))"', repl, c)
    # then, any legacy CMS footnote back-link that still has no on-page target is a dead external
    # link (mixed-content http to the retired CMS); unwrap it so the marker number stays as plain text
    c = re.sub(r'<a href="https?://[^"]*cms/sao/[^"]*#fn[^"]*"[^>]*>(.*?)</a>', r'\1', c, flags=re.S)
    return c

def strip_empty_footnotes(c):
    """Remove empty legacy footnote scaffolding left by the old CMS: empty footnote paragraphs
    (<p ... class="footnote"></p>, which can even duplicate an id, invalid HTML) and empty footnote
    markers (<sup ... class="footnote"></sup>). They render as blank space and are pure cruft."""
    c = re.sub(r'<p\b[^>]*class="footnote"[^>]*>\s*</p>\s*', '', c)
    c = re.sub(r'<sup\b[^>]*class="footnote"[^>]*>\s*</sup>', '', c)
    return c

def unwrap_links(c, substrings):
    """Unwrap dead / rotted / rights-encumbered external links whose href contains any of the given
    substrings (e.g. a retired press release or a defunct credit site), leaving the link text as
    plain words. Used to strip original hyperlinks a link-audit found broken, keeping the credit text."""
    for s in substrings:
        c = re.sub(r'<a\b[^>]*href="[^"]*' + re.escape(s) + r'[^"]*"[^>]*>(.*?)</a>', r'\1', c, flags=re.S)
    return c

def unwrap_lexicon(c, paths):
    """Remove specific broken Cosmos glossary links (e.g. R/rock, which Swinburne currently
    redirects to the unrelated 'Planet' entry) by unwrapping the <a class="lexicon-term"> around
    them, leaving the link text as plain words. `paths` is a list like ["R/rock"]."""
    for p in paths:
        # match any <a> whose href points at this cosmos path, with or without the lexicon-term
        # class and regardless of attribute order (some links carry the class, some do not)
        c = re.sub(r'<a\b[^>]*href="[^"]*cosmos/' + re.escape(p) + r'"[^>]*>(.*?)</a>',
                   r'\1', c, flags=re.S)
    return c

# --- equations (Canvas equation images) -------------------------------------------
# Canvas renders /equation_images/<LaTeX, URL-encoded twice>?scale=1 on request, with no login, so an
# equation can be written offline exactly as the Canvas editor writes it, and validated by fetching
# that URL (scripts/equations.py verify). Display equations become these images; inline symbols stay
# as <sub>/<sup> text (house-style.md). Bitmap equations are converted only from the spec's explicit
# `equations` list, which `equations.py sweep` drafts for review.

# a whole <img> tag: quote-aware (see _TAG_SPAN) and tolerant of redline sentinels between attributes
IMG_TAG = re.compile(r'<img\b(?:' + SENTINEL + r'|[^>"\'=]|=\s*"[^"]*"|=\s*\'[^\']*\'|=)*>', re.I)
EQ_PH = re.compile(r'\[\[eq:(.*?)\]\]', re.S)
_ATTR = re.compile(r'([a-zA-Z_:][\w:.-]*)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'=<>`]+)))?')

def eq_encode(latex):
    """The /equation_images/ path segment: the LaTeX URL-encoded twice, byte-identical to Canvas's."""
    return _quote(_quote(latex, safe=''), safe='')

def eq_decode(seg):
    return _unquote(_unquote(seg))

def _attr_escape(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def eq_src(latex, mode):
    """Relative in the paste-ready page (as the Canvas editor writes it); absolute on CANVAS_HOST in
    the mockup and redline, which are opened as local files and would otherwise show nothing."""
    path = f'/equation_images/{eq_encode(latex)}?scale=1'
    return path if mode == "fullpage" else f'https://{CANVAS_HOST}{path}'

def eq_tag(latex, mode):
    """A Canvas equation image for already-clean LaTeX (see clean_latex)."""
    a = _attr_escape(latex)
    return (f'<img class="equation_image" title="{a}" src="{eq_src(latex, mode)}" alt="LaTeX: {a}" '
            f'data-equation-content="{a}" data-ignore-a11y-check="" />')

# What legacy alt text holds that is not LaTeX: entities, and the characters normalise_entities makes
# of them in live HTML, mapped alike so the export and the live page give the same LaTeX.
_LATEX_MAP = [
    ('&ndash;', '-'), ('&mdash;', '-'), ('&minus;', '-'), ('&nbsp;', ' '), ('&times;', r'\times '),
    ('&mu;', r'\mu '), ('&Delta;', r'\Delta '), ('&pi;', r'\pi '), ('&deg;', r'^\circ '),
    ('&rsquo;', "'"), ('&lsquo;', "'"), ('&ldquo;', '"'), ('&rdquo;', '"'), ('&hellip;', r'\ldots '),
    ('–', '-'), ('—', '-'), ('−', '-'), ('\xa0', ' '), ('×', r'\times '), ('μ', r'\mu '),
    ('Δ', r'\Delta '), ('π', r'\pi '), ('°', r'^\circ '), ('’', "'"), ('‘', "'"), ('“', '"'), ('”', '"'),
    ('…', r'\ldots '),
]

def clean_latex(s, source="alt"):
    """(latex, problem). Normalise LaTeX taken from a legacy alt ("alt") or written in a spec
    ("spec"): legacy entities and their Unicode forms mapped to LaTeX, entities decoded, $...$, \\[...\\]
    or \\(...\\) delimiters stripped, whitespace collapsed. Refused, with the reason, when what is left
    is empty, holds non-ASCII, HTML markup (the old CMS left <ins> in some alts), more than one $...$
    group, or unbalanced braces. A spec string holding a control character almost always means a
    single backslash in JSON ("\\frac" is a form feed there), so that is refused with the fix."""
    if s is None:
        return None, "no LaTeX given"
    if source == "spec":
        ctl = sorted({repr(ch) for ch in s if ord(ch) < 32})
        if ctl:
            return None, (f"the LaTeX contains control character(s) {', '.join(ctl)}: in JSON write every "
                          f"backslash twice (\\\\frac, \\\\nu, \\\\times)")
    t = s
    for a, b in _LATEX_MAP:
        t = t.replace(a, b)
    t = html.unescape(t).strip()
    for pat in (r'\$+(.*?)\$+', r'\\\[(.*?)\\\]', r'\\\((.*?)\\\)'):
        m = re.fullmatch(pat, t, re.S)
        if m:
            t = m.group(1).strip()
            break
    t = re.sub(r'\s+', ' ', t).strip()
    if not t:
        return None, "no LaTeX left after cleaning"
    if re.search(r'</?[a-zA-Z][^>]*>', t):
        return None, f"it contains HTML markup left by the old CMS ({t[:60]}); write the LaTeX out"
    if re.search(r'(?<!\\)\$', t):
        return None, f"it holds more than one $...$ group ({t[:60]}); write the LaTeX out"
    bad = sorted({ch for ch in t if ord(ch) > 127})
    if bad:
        return None, f"it contains non-ASCII character(s) {''.join(bad)} ({t[:60]}); use LaTeX commands"
    depth = 0
    for m in re.finditer(r'(?<!\\)[{}]', t):
        depth += 1 if m.group(0) == '{' else -1
        if depth < 0:
            break
    if depth:
        return None, f"its braces do not balance ({t[:60]})"
    return t, None

# the old CMS ran alt text through Textile, which turned these marks around text into tags
_TEXTILE = (("ins", "+"), ("sup", "^"), ("sub", "~"), ("del", "-"), ("em", "_"), ("strong", "*"),
            ("b", "**"), ("i", "__"), ("code", "@"))

def alt_damage(alt):
    """Why a LaTeX alt was cut short, or None. Textile turned ^...^ into <sup style="...">, and the
    first quote of that style attribute ended the alt, so the rest of the LaTeX is gone: no repair is
    possible, the equation has to be read from the picture itself."""
    a = (alt or "").strip()
    if a.startswith("$") and not re.search(r'(?<!\\)\$$', a[1:]):
        return f"the alt text is cut off ({a[:40]}): it opens with $ but never closes"
    for m in re.finditer(r'<([a-z]+)\b[^>]*>', a):
        if f"</{m.group(1)}>" not in a[m.end():]:
            return f"the alt text is cut off inside markup ({a[:40]})"
    return None

def suggest_latex(alt):
    """A best guess for an alt the old CMS's Textile filter mangled (it turned "+...+" into
    <ins>...</ins>, "^...^" into <sup>...</sup>, and so on). None when the alt was cut off.
    A hint for the sweep only; a person confirms it in an `equations` entry."""
    if alt_damage(alt):
        return None
    s = re.sub(r'<span class="caps">(.*?)</span>', r'\1', alt or '', flags=re.S)
    for tag, mark in _TEXTILE:
        s = re.sub(rf'<{tag}\b[^>]*>(.*?)</{tag}>', lambda m: mark + m.group(1) + mark, s, flags=re.S)
    latex, problem = clean_latex(s)
    return latex

# A picture of ONE symbol in running text (the old CMS drew ~ | [ ] as pictures because Textile treats
# them as markup) is typed as text, not made an equation (house style: inline symbols are text).
# Entities keep the page ASCII.
SYMBOL_TEXT = {
    r"\sim": "~", r"\mid": "|", "|": "|", r"\vert": "|", "[": "[", "]": "]", "(": "(", ")": ")",
    r"\times": "&times;", r"\pm": "&plusmn;", r"\approx": "&asymp;", r"\le": "&le;", r"\leq": "&le;",
    r"\ge": "&ge;", r"\geq": "&ge;", "<": "&lt;", ">": "&gt;", r"\propto": "&prop;", r"^\circ": "&deg;",
    r"^{\circ}": "&deg;", r"\cdot": "&middot;", r"\to": "&rarr;", r"\rightarrow": "&rarr;",
    r"\infty": "&infin;", "-": "&minus;", "+": "+", "=": "=", "/": "/",
    **{"\\" + g: f"&{g};" for g in ("alpha", "beta", "gamma", "delta", "epsilon", "lambda", "mu", "nu", "pi",
                                    "rho", "sigma", "tau", "phi", "omega", "Delta", "Omega", "Sigma", "Lambda")},
}

def symbol_text(latex):
    """The text for LaTeX that is a single symbol, else None."""
    return SYMBOL_TEXT.get((latex or "").strip())

def check_symbol_text(text):
    """None if `text` is fit to replace a symbol picture: short plain text or entities, no tags."""
    if not isinstance(text, str) or not text.strip():
        return "\"text\" must be a non-empty string"
    if "<" in text or ">" in text or "[[" in text:
        return f"\"text\" must be plain text or entities, no tags (write &lt; for <): {text[:30]}"
    if len(html.unescape(text)) > 12:
        return f"\"text\" is for a single symbol, not a phrase ({text[:30]}); use \"latex\" for an equation"
    return None

def img_attrs(tag):
    """The attributes of an <img> tag (names lower-cased, values entity-decoded); sentinels ignored."""
    tag = re.sub(SENTINEL, '', tag)
    body = re.sub(r'^<img\b|/?>$', '', tag, flags=re.I)
    out = {}
    pos = 0
    while pos < len(body):
        m = _ATTR.search(body, pos)
        if not m:
            break
        val = next((g for g in m.groups()[1:] if g is not None), None)
        out[m.group(1).lower()] = html.unescape(val) if val is not None else ""
        pos = m.end()
    return out

def is_equation_image(attrs):
    return "equation_image" in attrs.get("class", "").split()

def is_bitmap_equation(attrs):
    """A picture of an equation: the old SAO CMS's teximage class, or its /files/tex/<hash> path."""
    if is_equation_image(attrs):
        return False
    return ("teximage" in attrs.get("class", "").split()
            or bool(re.search(r'/files/tex/[0-9a-f]{8,}\.(?:png|gif)', attrs.get("src", ""), re.I)))

def is_latex_picture(attrs):
    """A picture of an equation that still displays (kept in the course files, say): any other image
    whose alt is LaTeX ($...$, or one cut off by the old CMS). The gate fails it for its raw-LaTeX alt."""
    if is_equation_image(attrs) or is_bitmap_equation(attrs):
        return False
    a = attrs.get("alt", "").strip()
    if re.fullmatch(r'\$.*(?<!\\)\$|\\\(.*\\\)|\\\[.*\\\]', a, re.S):
        return True
    return a.startswith("$") and bool(alt_damage(a)) and bool(re.search(r'\\[a-zA-Z]|[\^_{<]', a))

def check_equation_tag(attrs):
    """None if a Canvas equation image is consistent, else what is wrong with it."""
    content = attrs.get("data-equation-content")
    if content is None:
        return "equation image without data-equation-content"
    if attrs.get("alt") != "LaTeX: " + content:
        return f"alt does not match its LaTeX ({content[:40]})"
    if "title" in attrs and attrs["title"] != content:
        return f"title does not match its LaTeX ({content[:40]})"
    m = re.match(r'(?:https?://([^/]+))?/equation_images/([^?#]+)', attrs.get("src", ""))
    if not m:
        return f"src is not a Canvas /equation_images/ URL ({content[:40]})"
    if m.group(1) and m.group(1).lower() != CANVAS_HOST.lower():       # host names ignore case
        return f"src points at {m.group(1)}, not {CANVAS_HOST} ({content[:40]})"
    if eq_decode(m.group(2)) != content:
        return f"src does not encode the same LaTeX as data-equation-content ({content[:40]})"
    return None

def page_equations(c):
    """The LaTeX of every Canvas equation image on a page, in page order."""
    return [a.get("data-equation-content", "") for a in map(img_attrs, IMG_TAG.findall(c))
            if is_equation_image(a)]

def img_locator(attrs):
    """A short, readable substring to name an image by in messages and in `equations` entries."""
    src = attrs.get("src", "")
    m = re.search(r'tex/([0-9a-f]{8})', src)
    if m:
        return "tex/" + m.group(1)
    # a course file: its id is in the live src and in data-api-endpoint, which the export keeps while
    # rewriting the src to viewer/files/..., so "files/<id>" names the same image in both
    for v in (src, attrs.get("data-api-endpoint", "")):
        m = re.search(r'files/(\d+)', v)
        if m:
            return "files/" + m.group(1)
    return src.rsplit("/", 1)[-1][:40]

# the spec fields new text is written in ([[eq: ...]] expands there) and the fields that locate text
# in the page (an equation is invisible to the matcher, so a placeholder there could never match)
_EQ_CONTENT = (("outdated", "fix"), ("additions", "what"), ("raw", "replace"), ("self_checks", "q"),
               ("self_checks", "a"))
_EQ_LOCATOR = (("outdated", "quote"), ("additions", "anchor"), ("raw", "find"))

def expand_eq(spec, mode, report):
    """A copy of spec with every [[eq: LaTeX]] in a content field replaced by an equation image."""
    spec = copy.deepcopy(spec)
    def sub(text, where):
        def one(m):
            latex, problem = clean_latex(m.group(1), "spec")
            if problem:
                report.append((f"[[eq: {m.group(1).strip()[:30]}]] in {where}: {problem}", 1))
                return m.group(0)
            return eq_tag(latex, mode)
        return EQ_PH.sub(one, text)
    for key, field in _EQ_CONTENT:
        for i, item in enumerate(spec.get(key, [])):
            if isinstance(item, dict) and isinstance(item.get(field), str):
                item[field] = sub(item[field], f"{key}[{i}].{field}")
    spec["objectives"] = [sub(o, f"objectives[{i}]") if isinstance(o, str) else o
                          for i, o in enumerate(spec.get("objectives", []))]
    for key, field in _EQ_LOCATOR:
        for i, item in enumerate(spec.get(key, [])):
            if isinstance(item, dict) and EQ_PH.search(item.get(field) or ""):
                report.append((f"[[eq: ...]] in {key}[{i}].{field}: equations are invisible to anchors; "
                               f"quote the words around it instead", 1))
    for i, a in enumerate(spec.get("remove_li", [])):
        if EQ_PH.search(a):
            report.append((f"[[eq: ...]] in remove_li[{i}]: equations are invisible to anchors", 1))
    return spec

# what may sit beside an image in a paragraph and still leave it alone on its line: whitespace, a no-break
# space, inline wrappers (the old CMS put some equations in <strong>) and redline placeholders
_ALONE = re.compile(r'(?:\s|&nbsp;|\xa0|</?(?:strong|b|em|i|span|u)\b[^>]*>|' + SENTINEL + r')*')
_P_OPEN = re.compile(r'<p(?=[\s>])[^>]*>', re.I)

def display_paragraph(c, s, e):
    """(start, end) of the opening <p ...> tag when the image c[s:e] is the only thing in its paragraph (a
    display equation, on its own line), else None. An equation inside a sentence is left inline."""
    opens = [m for m in _P_OPEN.finditer(c, 0, s)]
    if not opens:
        return None
    po = opens[-1]
    if c.find("</p>", po.end(), s) != -1:
        return None
    pe = c.find("</p>", e)
    if pe == -1 or not _ALONE.fullmatch(c, po.end(), s) or not _ALONE.fullmatch(c, e, pe):
        return None
    return po.start(), po.end()

def centred(tag):
    """The opening <p ...> tag with text-align: center, as Canvas's "Align centre" writes it; a tag that
    already sets text-align is left as the author made it."""
    if re.search(r'text-align\s*:', tag, re.I):
        return tag
    m = re.search(r'\sstyle="([^"]*)"', tag)
    if m:
        style = m.group(1).strip().rstrip(";").strip()
        return tag[:m.start()] + f' style="{style + "; " if style else ""}text-align: center;"' + tag[m.end():]
    return tag[:-1].rstrip() + ' style="text-align: center;">'

def apply_equations(c, spec, mode, mk, report, notes):
    """Replace each image named in the spec's `equations` list with a Canvas equation image, or with
    text for a one-symbol picture. Entry: {"img": "<substring of the <img> tag>", "latex": "..."} or
    {"img": ..., "text": "~"}, plus "expect": N (default 1). `img` must match exactly `expect` tags (any
    image, an existing equation_image included, e.g. to correct it)."""
    plans = []
    for i, ent in enumerate(spec.get("equations", [])):
        loc, expect = ent.get("img"), ent.get("expect", 1)
        has_latex, has_text = ent.get("latex") is not None, ent.get("text") is not None
        if not loc or has_latex == has_text:
            report.append((f"equations[{i}] needs \"img\" and one of \"latex\" or \"text\"", 0)); continue
        if has_text:
            new, problem = ent["text"], check_symbol_text(ent["text"])
        else:
            latex, problem = clean_latex(ent["latex"], "spec")
            new = eq_tag(latex, mode) if latex else None
        if problem:
            report.append((f"equations[{i}] ({loc[:30]}): {problem}", 1)); continue
        hits = [m for m in IMG_TAG.finditer(c) if loc in m.group(0)]
        if len(hits) != expect:
            report.append((f"equations[{i}] img \"{loc[:40]}\" matched {len(hits)} image(s), expected {expect}",
                           len(hits))); continue
        plans += [(m.start(), m.end(), new, has_text) for m in hits]
    starts = [p[0] for p in plans]
    for s in sorted({x for x in starts if starts.count(x) > 1}):
        report.append((f"equations: two entries name the same image at offset {s}", 2))
    if len(set(starts)) == len(starts):
        # an equation alone on its line is centred: its paragraph's opening tag changes too
        edits = [(s, e, new, "eq") for s, e, new, _ in plans]
        for s, e, _, is_text in plans:
            dp = None if is_text else display_paragraph(c, s, e)
            if dp and centred(c[dp[0]:dp[1]]) != c[dp[0]:dp[1]]:
                edits.append((dp[0], dp[1], centred(c[dp[0]:dp[1]]), "attr"))
        for s, e, new, kind in sorted(edits, reverse=True):
            c = mk.replace(c, s, e, new, kind)
        n_txt = sum(1 for p in plans if p[3])
        if plans:
            notes.append(f"equations: converted {len(plans) - n_txt}"
                         + (f", typed {n_txt} symbol(s) as text" if n_txt else ""))
    attrs = list(map(img_attrs, IMG_TAG.findall(c)))
    left = [img_locator(a) for a in attrs if is_bitmap_equation(a)]
    if left:
        notes.append(f"equations: {len(left)} bitmap equation(s) left as images ({', '.join(left[:6])}); "
                     f"run equations.py sweep to draft their entries")
    pics = [img_locator(a) for a in attrs if is_latex_picture(a)]
    if pics:
        notes.append(f"equations: {len(pics)} picture(s) of equations with raw-LaTeX alt left "
                     f"({', '.join(pics[:6])}); the gate fails them, so convert them with `equations` entries")
    return c

# --- checks on the LaTeX itself (warnings: a person or the equation checkers decide) ---------------
_UNITS = ("m", "km", "cm", "mm", "nm", "kg", "g", "s", "yr", "yrs", "Myr", "Gyr", "K", "AU", "au", "pc",
          "kpc", "Mpc", "Gpc", "ly", "J", "eV", "keV", "MeV", "GeV", "Hz", "kHz", "MHz", "GHz", "Jy", "mag")
_UNIT_AFTER_NUMBER = re.compile(
    r'(?<![\^_\w{])(\d+(?:\.\d+)?(?:\s*\^\s*(?:\{[^{}]*\}|\d))?)\s*'
    r'(?:\{\s*\\rm\s+|\\rm\s*\{|\\mathrm\s*\{|\\text\s*\{|\\textrm\s*\{)\s*('
    + '|'.join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True)) + r')\s*\}')
_OPERATOR = (r'\\(?:rightarrow|longrightarrow|leftarrow|leftrightarrow|Rightarrow|rightleftharpoons|to|'
             r'times|pm|propto|approx|sim|cdot|quad|qquad)(?![a-zA-Z])|[=+<>,]')
_HANGING_SCRIPT = re.compile(r'(' + _OPERATOR + r')\s*([\^_])\s*(\{[^{}]*\}|\w)')
_SCRIPT_ON_NUMBER = re.compile(
    r'(?<![\^_{\w.])(?!10\s*\^)(\d+)\s*\^\s*(\{\d+\}|\d)\s*(?:\\!\s*)?(?:\\rm\s*\{|\{\s*\\rm\s+|\\mathrm\s*\{)?\s*([A-Z][a-z]?)(?![a-z])')

def lint_latex(latex):
    """Warnings about LaTeX that renders but reads wrong, and reactions that do not balance."""
    if not latex:
        return []
    out = []
    for m in _HANGING_SCRIPT.finditer(latex):
        op = m.group(1).strip()
        out.append(f"a {'superscript' if m.group(2) == '^' else 'subscript'} hangs off \"{op}\" "
                   f"(\"{m.group(0).strip()[:30]}\"): for a prescript write {{}}{m.group(2)}{m.group(3)}")
    for m in _SCRIPT_ON_NUMBER.finditer(latex):
        n, a, el = m.group(1), m.group(2).strip("{}"), m.group(3)
        out.append(f"the superscript {a} sits on the number {n}, not on {el}: if it is {el}'s mass number "
                   f"write {n}\\,{{}}^{{{a}}}{el}")
    for m in _UNIT_AFTER_NUMBER.finditer(latex):
        out.append(f"the number {m.group(1).strip()} runs into the unit {m.group(2)}: put \\, between them")
    bal = check_reaction(latex)
    if bal:
        out.append(bal)
    return out

_ELEMENTS = ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se "
             "Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy "
             "Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es "
             "Fm Md No Lr").split()
Z_OF = {el: i + 1 for i, el in enumerate(_ELEMENTS)}
# particles: (mass number, charge when no charge is written)
_PARTICLES = {"e": (0, -1), "p": (1, 1), "n": (1, 0), r"\nu": (0, 0), r"\gamma": (0, 0), r"\alpha": (4, 2),
              r"\beta": (0, -1), r"h\nu": (0, 0)}
_ARROW = re.compile(r'\\(?:longrightarrow|rightarrow|Rightarrow|rightleftharpoons|leftrightarrow|to)(?![a-zA-Z])')

class _Unparsed(Exception):
    pass

def _reaction_text(latex):
    t = latex
    # an arrow with words over or under it ("sunlight") is an arrow
    t = re.sub(r'\\(?:overset|underset|stackrel)\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}\s*'
               r'\{\s*(\\(?:long)?rightarrow)\s*\}', r' \1 ', t)
    t = re.sub(r'\\xrightarrow\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}', r' \\rightarrow ', t)
    t = t.replace('\\ ', ' ')
    t = re.sub(r'\\(?:displaystyle|textstyle|left|right|quad|qquad)(?![a-zA-Z])|\\[,!;:]', ' ', t)
    for _ in range(3):       # unwrap upright text: \rm{X}, {\rm X}, \mathrm{X}, \text{X}
        t = re.sub(r'\\(?:rm|mathrm|text|textrm|mathit|mbox)\s*\{([^{}]*)\}', r'\1', t)
        t = re.sub(r'\{\s*\\rm\s+([^{}]*)\}', r'\1', t)
    t = re.sub(r'\\(?:bar|overline)\s*\{?\s*\\nu\s*\}?', r'\\nu', t)
    return t

def _split_plus(side):
    parts, cur, depth = [], "", 0
    for ch in side:
        depth += (ch == "{") - (ch == "}")
        if ch == "+" and depth == 0 and not cur.rstrip().endswith("^"):
            parts.append(cur); cur = ""
            continue
        cur += ch
    parts.append(cur)
    parts = [p.strip() for p in parts]
    if any(not p for p in parts):
        raise _Unparsed()
    return parts

def _charge(s):
    s = s.strip("{} ")
    if re.fullmatch(r'\++', s):
        return len(s)
    if re.fullmatch(r'-+', s):
        return -len(s)
    m = re.fullmatch(r'(\d+)\s*([+-])', s) or re.fullmatch(r'([+-])\s*(\d+)', s)
    if m:
        n, sign = (m.group(1), m.group(2)) if m.group(1).isdigit() else (m.group(2), m.group(1))
        return int(n) * (1 if sign == "+" else -1)
    raise _Unparsed()

def _species(s):
    """(coefficient, A or None, Z or None, charge or None, particle or None, element Counter)."""
    m = re.match(r'\s*(\d+)?\s*', s)
    coef = int(m.group(1)) if m.group(1) else 1
    rest = s[m.end():]
    A = Z = None
    rest = re.sub(r'^\{\s*\}', '', rest).lstrip()
    while True:
        m = re.match(r'([\^_])\s*(\{\s*(-?\d+)\s*\}|(\d))\s*', rest)
        if not m:
            break
        val = int(m.group(3) if m.group(3) is not None else m.group(4))
        if m.group(1) == "^":
            if A is not None:
                raise _Unparsed()
            A = val
        else:
            if Z is not None:
                raise _Unparsed()
            Z = val
        rest = rest[m.end():]
    q = None
    m = re.search(r'\^\s*(\{[^{}]*\}|[+-])\s*$', rest)
    if m:
        q = _charge(m.group(1))
        rest = rest[:m.start()]
    body = re.sub(r'\(\s*[a-z][a-z ]*\)', '', rest)           # "(space)" and the like
    body = re.sub(r'\s+', '', body)
    body = re.sub(r'_\{?(?:e|\\mu|\\tau)\}?$', '', body) if body.startswith(r"\nu") else body
    if body in _PARTICLES:
        return coef, A, Z, q, body, None
    if not body or not re.fullmatch(r'(?:[A-Z][a-z]?(?:_\{?\d+\}?|_\d)?)+', body):
        raise _Unparsed()
    counts = {}
    for el, n1, n2 in re.findall(r'([A-Z][a-z]?)(?:_\{(\d+)\}|_(\d))?', body):
        if el not in Z_OF:
            raise _Unparsed()
        counts[el] = counts.get(el, 0) + int(n1 or n2 or 1)
    return coef, A, Z, q, None, counts

def check_reaction(latex):
    """None, or why a reaction written in the LaTeX does not balance. Nuclear reactions (prescripts or
    particles) must conserve mass number and charge (a nucleus's charge: as written, else its Z);
    chemical ones conserve each element and charge. Anything not parsed with confidence returns None,
    so this never raises a false alarm on notation it does not understand."""
    t = _reaction_text(latex or "")
    sides = _ARROW.split(t)
    if len(sides) < 2:
        return None
    try:
        parsed = [[_species(sp) for sp in _split_plus(side)] for side in sides]
    except _Unparsed:
        return None
    flat = [x for side in parsed for x in side]
    nuclear = any(x[1] is not None or x[2] is not None or (x[4] and x[4] not in (r"\gamma", r"h\nu"))
                  for x in flat)

    def totals(side):
        A = q = 0; a_known = True; els = {}
        for coef, a, z, ch, part, counts in side:
            if part:
                pa, pq = _PARTICLES[part]
                A += coef * (a if a is not None else pa)
                q += coef * (ch if ch is not None else (z if z is not None else pq))
                continue
            if nuclear:
                if len(counts) != 1 or sum(counts.values()) != 1:
                    raise _Unparsed()
                el = next(iter(counts))
                if a is None:
                    a_known = False
                else:
                    A += coef * a
                q += coef * (ch if ch is not None else (z if z is not None else Z_OF[el]))
            else:
                for el, n in counts.items():
                    els[el] = els.get(el, 0) + coef * n
                q += coef * (ch or 0)
        return A, a_known, q, els

    problems = []
    try:
        tot = [totals(side) for side in parsed]
    except _Unparsed:
        return None
    for i in range(len(tot) - 1):
        (a1, k1, q1, e1), (a2, k2, q2, e2) = tot[i], tot[i + 1]
        bad = []
        if nuclear and k1 and k2 and a1 != a2:
            bad.append(f"mass number {a1} on the left, {a2} on the right")
        if q1 != q2:
            bad.append(f"charge {q1:+d} on the left, {q2:+d} on the right")
        for el in sorted(set(e1) | set(e2)):
            if e1.get(el, 0) != e2.get(el, 0):
                bad.append(f"{el} {e1.get(el, 0)} on the left, {e2.get(el, 0)} on the right")
        if bad:
            step = f" (step {i + 1})" if len(tot) > 2 else ""
            problems.append(f"the reaction does not balance{step}: " + "; ".join(bad))
    return "; ".join(problems) or None

# --- references -----------------------------------------------------------------
def included_refs(refs):
    """Split a refs list into (attached, dropped). A ref is dropped if it sets "include": false, or
    "resolves": false (its URL failed a link check), except JPL pages, which block automated checks
    but resolve in a browser. Shared by attach_refs.py, build_redline.py, progress.py and gate.py."""
    keep = lambda r: r.get("include", True) and (r.get("resolves", True) or "jpl.nasa.gov" in r["url"])
    return [r for r in refs if keep(r)], [r for r in refs if not keep(r)]

def ref_label(r):
    """The References-list text for a ref: its ApJ "citation" (else its plain "label"), with no em/en
    dashes and any bare "&" (e.g. "X & Y") escaped for valid HTML."""
    cite = strip_dashes(r.get("citation") or r.get("label"))
    return re.sub(r'&(?!amp;|[a-zA-Z]+;|#)', '&amp;', cite)

# --- the page pipeline (one code path for the mockup, the full page and the redline) --------------
class Plain:
    """Writes each edit as-is: what the mockup and the paste-ready full page get. build_redline.py
    passes a subclass that records each edit for highlighting instead (same positions, same order)."""
    def replace(self, c, s, e, new, kind):
        return c[:s] + new + c[e:]

    def insert(self, c, pos, new, kind):
        return c[:pos] + new + c[pos:]

    def find_exact(self, c, needle):
        """(start, end) of every non-overlapping exact occurrence of needle (for `raw` edits)."""
        out, i = [], c.find(needle)
        while i != -1:
            out.append((i, i + len(needle)))
            i = c.find(needle, i + len(needle))
        return out

    def finalised(self, before, after):
        return after


def finalise(c, spec, notes=None):
    """The house-style pass every page gets after its edits (dashes, figure styling, spelling,
    footnotes, link unwrapping, and the mechanical output cleanups)."""
    c = finalise_figures(strip_dashes(c))
    if spec.get("uk_spelling"):
        skipped = []
        c = normalise_spelling(c, skipped=skipped)
        if skipped and notes is not None:
            counts = {w: skipped.count(w) for w in sorted(set(skipped))}
            notes.append("spelling: left capitalised US form(s) alone in case they are names: "
                         + ", ".join(f"{w} (x{n})" for w, n in counts.items()))
    if spec.get("localise_footnotes"):
        c = localise_footnotes(c)
        c = strip_empty_footnotes(c)
    if spec.get("unwrap_lexicon"):
        c = unwrap_lexicon(c, spec["unwrap_lexicon"])
    if spec.get("unwrap_links"):
        c = unwrap_links(c, spec["unwrap_links"])
    c = secure_img_srcs(c)       # http:// image srcs -> https:// (Canvas blocks mixed content)
    c = fix_decorative_alt(c)    # drop data-decorative="true" on images that carry real alt text
    c = strip_highlight(c)       # remove leftover #ffcc99 slide-highlight on inline spans
    c = dedupe_ids(c)            # make duplicate element ids unique (broken Canvas in-page anchors)
    return c


def _apply_figure(c, fig, mode, mk, report):
    html_ = fig_html(fig, mode)
    md = fig["mode"]
    if md == "after":
        if fig.get("is_heading"):
            e = find_heading_end(c, fig["anchor"])
            if e is None:
                report.append(("heading (after): " + fig["anchor"][:45], 0)); return c
            return mk.insert(c, e, "\n" + html_, "block")
        pos, cnt = locate_after(c, fig["anchor"])
        if cnt != 1:
            report.append((fig["anchor"][:60], cnt)); return c
        return mk.insert(c, pos, "\n" + html_, "block")
    if md == "replace_figure":
        s, e, cnt = find_span(c, fig["old_marker"])
        if cnt != 1:
            report.append(("figure old_marker: " + fig["old_marker"][:45], cnt)); return c
        fs = c.rfind("<figure", 0, s); fe = c.find("</figure>", e)
        if fs == -1 or fe == -1:
            report.append(("enclosing <figure> for: " + fig["old_marker"][:40], 0)); return c
        return mk.replace(c, fs, fe + len("</figure>"), html_, "block")
    if md == "replace_img":
        # a bare <p><img src=...OLD...></p> (original figure with no <figure>/caption) becomes a proper
        # captioned figure. old_src is a unique substring of the image tag (e.g. "files/1234").
        m = re.search(r'<p>\s*<img\b[^>]*' + re.escape(fig["old_src"]) + r'[^>]*>\s*</p>', c)
        if not m:
            report.append(("replace_img src: " + fig["old_src"][:40], 0)); return c
        return mk.replace(c, m.start(), m.end(), html_, "block")
    if md == "replace_after_heading":
        e = find_heading_end(c, fig["anchor"])
        if e is None:
            report.append(("heading for replace: " + fig["anchor"][:45], 0)); return c
        pos = e; fs = -1
        for _ in range(fig.get("nth", 1)):
            fs = c.find("<figure", pos)
            if fs == -1:
                break
            pos = c.find("</figure>", fs) + len("</figure>")
        fe = c.find("</figure>", fs) if fs != -1 else -1
        if fs == -1 or fe == -1:
            report.append((f"no #{fig.get('nth', 1)} <figure> after heading: " + fig["anchor"][:34], 0)); return c
        return mk.replace(c, fs, fe + len("</figure>"), html_, "block")
    report.append(("unknown figure mode " + md, 0))
    return c


def apply_page(c, spec, cfg, mode, mod, mk=None, notes=None):
    """Apply one page's edits in the fixed order, then the finalise pass. Returns (c, report), where
    report lists every edit that could not be placed as (label, match count); empty = all applied.
    mode: "mockup" | "fullpage" | "redline". mk: how each edit is written (Plain unless redlining).
    notes: an optional list that collects info lines worth printing (links carried over, etc.).
    Order: hero, outdated, raw, remove_li, equations, additions, figures, objectives box, self-checks,
    finalise. [[eq: LaTeX]] placeholders in spec text are expanded before anything else."""
    mk = mk or Plain()
    report = []
    notes = [] if notes is None else notes
    src_mode = "mockup" if mode == "redline" else mode     # the redline is built from the export
    spec = expand_eq(spec, src_mode, report)

    # 1. hero (find_hero decides where it goes; the replaced heading's id is carried over)
    h = cfg["hero"]
    hp = find_hero(c, h["title"])
    rest = c if hp.mode == "prepend" else c[:hp.start] + c[hp.heading_end:]
    hid = hp.hid or (None if re.search(r'\sid="1"', rest) else "1")
    hero_html = hero(h["section"], h["title"], h["hook"], h["url"], h["credit"],
                     module=h.get("module", f"Module {mod}"), bg_pos=h.get("bg_pos", "center"), hid=hid)
    if hp.mode == "prepend":
        c = mk.insert(c, 0, hero_html + "\n", "hero")
        notes.append("hero: added above the page (it does not open with its title heading)")
    elif hp.mode == "title+figure" and not h.get("keep_top_figure"):
        c = mk.replace(c, hp.start, hp.end, hero_html, "hero")
        cap = re.search(r'<figcaption\b[^>]*>(.*?)</figcaption>', hp.figure, re.S)
        alt = re.search(r'\balt="([^"]*)"', hp.figure)
        what = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', cap.group(1)))).strip() if cap \
            else (alt.group(1) if alt else "no caption")
        notes.append(f"hero: replaced the title and the first figure (\"{what[:60]}\"); "
                     f"set \"keep_top_figure\": true in the hero to keep that figure")
    else:
        c = mk.replace(c, hp.start, hp.heading_end, hero_html, "hero")
        notes.append("hero: replaced the title heading" +
                     ("; kept the first figure under it" if hp.mode == "title+figure" else ""))

    # 2. outdated fixes (tolerant replace; links inside the quote carried over, unsafe spans refused)
    for o in spec["outdated"]:
        s, e, new, cnt, problem, why = plan_replace(c, o["quote"], o["fix"], o.get("drop_links", False),
                                                     o.get("drop_formatting", False), o.get("drop_images", False))
        if cnt != 1:
            report.append((o["quote"][:60], cnt)); continue
        if problem:
            report.append((f"{o['quote'][:50]}  REFUSED: {problem}", 1)); continue
        notes.extend(why)
        c = mk.replace(c, s, e, new, "diff")

    # 3. exact-HTML edits; each must match exactly once. `only` limits one to the mockup or full page.
    for rr in spec.get("raw", []):
        if rr.get("only") and rr["only"] != src_mode:
            continue
        hits = mk.find_exact(c, rr["find"])
        if len(hits) != 1:
            report.append((f"raw (n={len(hits)}): " + rr["find"][:35], len(hits))); continue
        c = mk.replace(c, hits[0][0], hits[0][1], rr.get("replace", ""), "diff")

    # 4. remove a whole enclosing <li>...</li> by a tolerant text anchor (e.g. a fabricated reference)
    for anchor in spec.get("remove_li", []):
        s, e, cnt = find_span(c, anchor)
        if cnt != 1:
            report.append((f"remove_li (n={cnt}): " + anchor[:35], cnt)); continue
        ls = c.rfind("<li", 0, s); le = c.find("</li>", e)
        if ls == -1 or le == -1:
            report.append(("remove_li no enclosing <li>: " + anchor[:30], 0)); continue
        start = len(c[:ls].rstrip())        # also swallow the whitespace before the removed <li>
        c = mk.replace(c, start, le + len("</li>"), "", "block")

    # 4b. bitmap equations -> Canvas equation images, from the explicit list. After every step that
    #     locates source HTML (so `raw` finds still see the bitmap), before anything is added.
    c = apply_equations(c, spec, src_mode, mk, report, notes)

    # 5. additions (block-safe insert after the paragraph containing the anchor)
    for a in spec["additions"]:
        pos, cnt = locate_after(c, a["anchor"])
        if cnt != 1:
            report.append((a["anchor"][:60], cnt)); continue
        alone = [m for m in IMG_TAG.finditer(a["what"]) if is_equation_image(img_attrs(m.group(0)))]
        p_open = ('<p style="text-align: center;">' if len(alone) == 1 and
                  _ALONE.fullmatch(a["what"][:alone[0].start()] + a["what"][alone[0].end():]) else "<p>")
        c = mk.insert(c, pos, "\n" + p_open + a["what"] + "</p>", "block")

    # 6. figures
    for fig in cfg.get("figures", []):
        c = _apply_figure(c, fig, mode, mk, report)

    # 7. objectives box + self-checks
    pos = find_objectives_pos(c)
    if pos is None:
        report.append(("OBJECTIVES insert", 0))
    else:
        c = mk.insert(c, pos, "\n" + objectives_box(spec["objectives"]), "block")
    pos = find_selfcheck_pos(c, spec.get("selfcheck_before"))
    if pos is None:
        report.append(("SELFCHECK insert", 0))
    else:
        c = mk.insert(c, pos, selfcheck_block(spec["self_checks"]) + "\n", "block")

    # 8. finalise
    before = c
    c = mk.finalised(before, finalise(c, spec, notes))

    # the house-style no-dash rule must actually hold (in any spelling, entities included): anything
    # strip_dashes missed is a leak the build refuses to ship
    n = count_dashes(c)
    if n:
        report.append(("em/en dash(es) survived strip_dashes (house-style breach)", n))
    # a placeholder left in the page was written somewhere it is not expanded (the hero, a caption...);
    # shipped, the spelling and dash passes would also have rewritten the LaTeX inside it
    n = c.count("[[eq:")
    if n:
        report.append(("[[eq: ...]] placeholder left unexpanded (only spec text fields expand it)", n))
    return c, report

# --- outputs ------------------------------------------------------------------
def canvasify_imgs(c):
    """Turn each RETAINED export image into a live-Canvas image reference, using the file id the
    export already recorded in its data-api-endpoint. The export writes retained images as
    src="viewer/files/...?canvas_download=1" data-api-endpoint=".../courses/<cid>/files/<fid>";
    the live course needs src="https://<CANVAS_HOST>/courses/<cid>/files/<fid>/download?wrap=1".
    New (hotlinked) figures have no data-api-endpoint and are left untouched. (The full page is normally
    built from live HTML, which already carries live srcs; this only matters for export-built pages.)"""
    def repl(m):
        tag = m.group(0)
        em = re.search(r'data-api-endpoint="https://[^"]*?/courses/(\d+)/files/(\d+)"', tag)
        if not em or 'src="viewer/files/' not in tag:
            return tag
        newsrc = f'https://{CANVAS_HOST}/courses/{em.group(1)}/files/{em.group(2)}/download?wrap=1'
        return re.sub(r'src="[^"]*"', 'src="' + newsrc.replace('\\', '\\\\') + '"', tag, count=1)
    return re.sub(r'<img\b[^>]*>', repl, c)

def write_fullpage(c, out_path):
    c = canvasify_imgs(c)
    c = re.sub(r'\?canvas_download=1(?:&amp;canvas_qs_wrap=1)?', '', c)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(c)
    return c.count("viewer/files/")

def write_mockup(c, out_path, title):
    c = re.sub(r'\?canvas_download=1(?:&amp;canvas_qs_wrap=1)?', '', c)
    c = c.replace('src="viewer/files/', f'src="{EXPORT_REL}').replace(' data-decorative="true"', '')
    shell = f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PREVIEW &mdash; {title}</title><style>
  body {{ font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; line-height:1.6; color:#1a1a1a; background:#fafafa; margin:0; }}
  .banner {{ background:#0b3d5c; color:#fff; padding:10px 16px; font-size:14px; }} .banner b {{ color:#ffd75e; }}
  .wrap {{ max-width:820px; margin:0 auto; padding:24px 20px 90px; background:#fff; }}
  h2 {{ font-size:1.7em; margin-top:1.4em; color:#0b3d5c; }} h3 {{ font-size:1.25em; margin-top:1.4em; color:#134c73; }} h4 {{ font-size:1.05em; color:#333; }}
  figure {{ margin:18px auto; text-align:center; }} figure img {{ max-width:100%; max-height:400px; width:auto; height:auto; border-radius:6px; box-shadow:0 1px 6px rgba(0,0,0,.18); }}
  figcaption {{ font-size:.85em; color:#555; margin-top:6px; }}
  table {{ border-collapse:collapse; margin:10px auto; }} td,th {{ border:1px solid #ccc; padding:4px 8px; }}
  hr {{ border:0; border-top:1px solid #e2e2e2; margin:24px 0; }} a.lexicon-term {{ color:#1a6; text-decoration:none; border-bottom:1px dotted #1a6; }}
  img[data-new] {{ outline:3px solid #ffd75e; outline-offset:3px; }}
</style></head><body>
<div class="banner">PREVIEW &mdash; <b>{title}</b> (middle ground). New images ringed yellow.</div>
<div class="wrap">
{c}
</div></body></html>"""
    # ring new-images in the preview; skip any that fig_html already tagged (self-hosted figures) to
    # avoid a duplicate data-new attribute
    shell = re.sub(r'(?<!data-new="1" )src="\.\./new-images/', 'data-new="1" src="../new-images/', shell)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(shell)
    return len(shell)
