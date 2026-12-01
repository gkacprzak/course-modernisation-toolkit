#!/usr/bin/env python3
"""Canvas equation images: find the pictures of equations on a page, check every equation renders, and
record that the equation checkers have reviewed them.

Usage:
  python3 scripts/equations.py sweep   <module> [key]
  python3 scripts/equations.py verify  <module> [key] [--refresh]
  python3 scripts/equations.py review  <module> [key]
  python3 scripts/equations.py approve <module> [key] --by "<who checked them>" [--notes notes.json]
  python3 scripts/equations.py fixsheet <path/to/viewer/course-data.js> --out <folder> [--host <canvas host>] [--no-verify]
  python3 scripts/equations.py check-pasted <folder> [pasted file or folder] [--host <canvas host>]

sweep   reads each page's export HTML (_work/<slug>/<key>.html) and, when pasted, its live HTML. It lists
        every picture of an equation: the old SAO CMS's `teximage` pictures (whose files no longer load),
        pictures kept in the course files whose alt is LaTeX (they display, but the alt is raw LaTeX),
        and pictures of a single symbol (~ | [ ], drawn as pictures because the old CMS's Textile treats
        them as markup; house style types them as text). It also lists Canvas equation images already on
        the page, and images merely shaped like an equation (a review candidate only: banners are shaped
        alike). It then prints a ready-to-paste `equations` list for the page's spec: LaTeX read from each
        alt, or "text" for a symbol. An alt the old CMS mangled gets a suggested repair; one it cut off
        gets a "_check" naming the picture file to read the equation from. Under each item it prints the
        automatic checks (build_lib.lint_latex: scripts hanging off an arrow, a number running into its
        unit, a reaction that does not balance). Nothing is converted without an entry in the spec.
        Exit 1 if any picture of an equation or symbol is not yet in the spec.

verify  collects the LaTeX of every equation image on the built full pages and asks Canvas's renderer
        (https://<CANVAS_HOST>/equation_images/..., no login needed) to draw it. Results are kept in
        <BASE>/_work/equations_verified.json, so each LaTeX string is fetched once (--refresh fetches
        again). Exit 1 if any equation fails to render or Canvas cannot be reached. It also prints the
        automatic checks. The gate refuses a page whose equations have not been verified, or failed.

review  writes _work/<slug>/equations-review.md, the worksheet the two equation checkers work through
        (prompts/2-verification-review.md): for every converted picture and every other equation on the
        built page, where it is, the old picture (file and alt), the new LaTeX or text, its render URL,
        whether it is verified, and the automatic checks. It also writes the module's equations sheet,
        <deliver>/changes-highlighted/equations.html: the same items, for people (old picture beside what
        Canvas draws, notes, checks, verified and reviewed). The redline links each equation to it.

approve records every equation on the built full pages as reviewed, in <BASE>/_work/equations_reviewed.json,
        once the checkers' findings are fixed and the pages rebuilt and verified. It refuses equations
        that are not verified. --notes takes a JSON file {latex: "the checkers' finding"} to keep with
        each record; the sheet shows it. The gate refuses a page with an equation nobody has reviewed.

fixsheet and check-pasted fix a whole course's equations by hand, with no project: see equation_fix.py
        and prompts/4-equation-fix-sheet.md. --host names the course's Canvas (as in the browser's address
        bar): fixsheet keeps it in the sheet's decisions.json, and check-pasted uses it for that check only.
        Without it, the sheet's own host is used, else CANVAS_HOST in build_lib.py, as for the other commands.
"""
import datetime, hashlib, html, json, os, re, sys, urllib.error, urllib.request
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B

# shape of a picture that may be an equation: short and wide. Review candidates only (a 639x100 banner
# fits too); a real course's equations run from 70x18 to 392x52, plus one 271x116.
SHAPE_MAX_H, SHAPE_MIN_ASPECT = 130, 1.4
_MATHJAX_ERROR = ("<merror", "MJXc-merror", "data-mjx-error")


# --- the verification cache ----------------------------------------------------------------------
def cache_path():
    return os.path.join(B.BASE, "_work", "equations_verified.json")


def load_cache():
    """{latex: record} for this CANVAS_HOST; {} when missing, unreadable, or kept for another host."""
    try:
        data = B.load_json(cache_path())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("host") != B.CANVAS_HOST:
        return {}
    return data.get("equations", {}) or {}


def save_cache(entries):
    """Write the cache atomically (a temporary file, then os.replace)."""
    path = cache_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"host": B.CANVAS_HOST, "equations": entries}, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def status(latex, cache):
    """"ok", "failed" or "unverified" for one LaTeX string."""
    rec = cache.get(latex)
    if not rec:
        return "unverified"
    return "ok" if rec.get("ok") else "failed"


# --- the review record (the equation checkers' sign-off) ----------------------------------------
def review_path():
    return os.path.join(B.BASE, "_work", "equations_reviewed.json")


def load_reviews():
    """{latex: {verdict, by, date, pages}}; {} when missing or unreadable."""
    try:
        data = B.load_json(review_path())
    except (OSError, ValueError):
        return {}
    return (data.get("equations", {}) or {}) if isinstance(data, dict) else {}


def save_reviews(entries):
    path = review_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"equations": entries}, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def reviewed(latex, reviews):
    rec = reviews.get(latex)
    return bool(rec and rec.get("verdict") == "ok")


# --- asking Canvas to render ---------------------------------------------------------------------
def render_url(latex):
    return f"https://{B.CANVAS_HOST}/equation_images/{B.eq_encode(latex)}?scale=1"


def _fetch(url, timeout=25):
    """(HTTP status, Content-Type, body). HTTP errors are returned, not raised."""
    req = urllib.request.Request(url, headers={"User-Agent": "course-modernisation-toolkit equation check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, (e.headers.get("Content-Type", "") if e.headers else ""), b""


def verify(latex, fetch=None):
    """(ok, status, detail). ok is True when Canvas draws the LaTeX, False when it cannot (HTTP 422
    is a LaTeX syntax error; an SVG carrying a MathJax error is a LaTeX error MathJax caught), and None
    when the renderer could not be asked (no network, a server error), which is never cached."""
    try:
        code, ctype, body = (fetch or _fetch)(render_url(latex))
    except OSError as e:                       # URLError, timeouts and socket errors are all OSErrors
        return None, None, f"could not reach {B.CANVAS_HOST}: {e}"
    if code == 422:
        return False, 422, "Canvas could not parse the LaTeX (HTTP 422)"
    if code is None or code >= 500:
        return None, code, f"Canvas returned HTTP {code}; try again later"
    if code != 200:
        return False, code, f"HTTP {code} from the renderer"
    if "svg" not in (ctype or ""):
        return False, code, f"HTTP 200 but not an SVG ({ctype or 'no content type'})"
    text = body.decode("utf-8", "replace")
    if any(marker in text for marker in _MATHJAX_ERROR):
        return False, code, "it renders, but MathJax reports an error in the LaTeX"
    return True, code, f"renders ({len(body)} bytes of SVG)"


def verify_all(latexes, refresh=False, fetch=None, out=print):
    """Verify each distinct LaTeX string (from the cache unless refresh). Returns (exit code, cache)."""
    cache = load_cache()
    failed = unreachable = checked = 0
    today = datetime.date.today().isoformat()
    for latex in dict.fromkeys(latexes):
        if not refresh and latex in cache:
            rec = cache[latex]
            out(f"  {'ok' if rec.get('ok') else 'FAILED':7} (checked {rec.get('checked', '?')})  {latex}")
            failed += not rec.get("ok")
            continue
        ok, code, detail = verify(latex, fetch)
        checked += 1
        if ok is None:
            unreachable += 1
            out(f"  {'NOT CHECKED':7}  {latex}: {detail}")
            continue
        cache[latex] = {"ok": ok, "status": code, "detail": detail, "checked": today}
        failed += not ok
        out(f"  {'ok' if ok else 'FAILED':7}  {latex}" + ("" if ok else f": {detail}"))
    if checked:
        save_cache(cache)
    n = len(dict.fromkeys(latexes))
    out(f"\n{n} distinct equation(s): {n - failed - unreachable} render, {failed} failed, "
        f"{unreachable} could not be checked.")
    return (1 if failed or unreachable else 0), cache


# --- finding equations on a page -----------------------------------------------------------------
def _dims(attrs):
    try:
        return int(attrs.get("width", "")), int(attrs.get("height", ""))
    except ValueError:
        return None, None


def shape_candidate(w, h):
    """True for a short, wide picture that might be an equation (needs both dimensions)."""
    return bool(w and h and h <= SHAPE_MAX_H and w / h >= SHAPE_MIN_ASPECT)


def _context(html_, start, end, width=70):
    """The words just before and after html_[start:end], as plain text. The windows are cut from raw
    HTML, so a window that starts inside a tag, or ends inside a tag or an entity, is trimmed first."""
    pre, post = html_[max(0, start - 600):start], html_[end:end + 600]
    gt, lt = pre.find(">"), pre.find("<")
    if gt != -1 and (lt == -1 or gt < lt):
        pre = pre[gt + 1:]
    pre = re.sub(r'^[#\w]{1,8};', '', pre)
    lt = post.rfind("<")
    if lt != -1 and post.find(">", lt) == -1:
        post = post[:lt]
    post = re.sub(r'&[#\w]*$', '', post)
    clean = lambda h: re.sub(r'\s+', ' ', html.unescape(B._norm_index(h)[0])).strip()
    return clean(pre)[-width:], clean(post)[:width]


def export_file(src, P=None, files=None):
    """The export's own copy of a picture (src viewer/files/...), when it is on disk; else None. The
    export's files folder is found from a project's paths (P) or given directly (files)."""
    m = re.match(r'viewer/files/([^?#]+)', src or "")
    if not m or not (P or files):
        return None
    root = files if files else os.path.join(P["mock"], B.EXPORT_REL)
    path = os.path.normpath(os.path.join(root, unquote(m.group(1))))
    return path if os.path.exists(path) else None


# kinds a spec's `equations` entry converts: a broken old-CMS picture, a picture still on display, a symbol
CONVERTIBLE = ("bitmap", "picture", "symbol")


def scan(html_, P=None, files=None):
    """Every image on a page that is, or may be, an equation, in page order. Each item is a dict:
    kind ("bitmap" | "picture" | "symbol" | "equation" | "shape"), locator, latex, text, problem,
    damaged, suggestion, file, broken, lint, w, h, context, tag. "bitmap" and "symbol" pictures are on
    the retired CMS (broken); a "picture" still displays but has raw-LaTeX alt text."""
    found = []
    for m in B.IMG_TAG.finditer(html_ or ""):
        attrs = B.img_attrs(m.group(0))
        w, h = _dims(attrs)
        item = dict(locator=B.img_locator(attrs), w=w, h=h, tag=m.group(0), latex=None, text=None,
                    problem=None, damaged=False, suggestion=None, file=None, broken=False, lint=[],
                    context=_context(html_, m.start(), m.end()))
        if B.is_equation_image(attrs):
            item.update(kind="equation", latex=attrs.get("data-equation-content"),
                        problem=B.check_equation_tag(attrs))
        elif B.is_bitmap_equation(attrs) or B.is_latex_picture(attrs):
            alt = attrs.get("alt", "")
            latex, problem = B.clean_latex(alt)
            damage = B.alt_damage(alt)
            if damage:
                latex, problem = None, damage
            item.update(kind="bitmap" if B.is_bitmap_equation(attrs) else "picture", latex=latex,
                        problem=problem, damaged=bool(damage), broken=B.is_bitmap_equation(attrs),
                        file=export_file(attrs.get("src"), P, files))
            if problem and not damage:
                item["suggestion"] = B.suggest_latex(alt)
            if latex and B.symbol_text(latex) is not None:
                item.update(kind="symbol", text=B.symbol_text(latex))
        elif shape_candidate(w, h):
            item.update(kind="shape")
        else:
            continue
        if item["kind"] != "symbol":
            item["lint"] = B.lint_latex(item["latex"] or item["suggestion"])
        found.append(item)
    return found


def draft_entries(items, spec_equations=()):
    """The `equations` entries a spec still needs for these pictures (one per distinct image, with
    "expect" when the same image appears more than once): "text" for a symbol, else "latex"."""
    handled = [e.get("img", "") for e in spec_equations if e.get("img")]
    entries, seen = [], {}
    for it in items:
        if it["kind"] not in CONVERTIBLE or any(loc and loc in it["tag"] for loc in handled):
            continue
        if it["locator"] in seen:
            seen[it["locator"]]["expect"] = seen[it["locator"]].get("expect", 1) + 1
            continue
        if it["kind"] == "symbol":
            ent = {"img": it["locator"], "text": it["text"]}
        else:
            ent = {"img": it["locator"], "latex": it["latex"] or it["suggestion"] or ""}
        if it["damaged"]:
            where = it["file"] or B.img_attrs(it["tag"]).get("src", "")
            ent["_check"] = f"{it['problem']}; read the equation from the picture ({where}) and write its LaTeX"
        elif it["problem"]:
            ent["_check"] = (f"alt could not be used as it stands ({it['problem'][:70]}); "
                             + ("the LaTeX is a suggested repair, confirm it" if it["suggestion"]
                                else "write the LaTeX from the page context"))
        seen[it["locator"]] = ent
        entries.append(ent)
    return entries


def _page_keys(P):
    keys = sorted(f[:-5] for f in os.listdir(P["work"]) if f.endswith(".html")) if os.path.isdir(P["work"]) else []
    return keys


def sweep(mod, key=None, out=print):
    P = B.paths(mod)
    keys = [key] if key else _page_keys(P)
    missing = 0
    for k in keys:
        export = f"{P['work']}/{k}.html"
        if not os.path.exists(export):
            out(f"== {k}: no export HTML at {export}"); missing += 1; continue
        spec_path = f"{P['specs']}/{k}.json"
        spec = B.load_json(spec_path) if os.path.exists(spec_path) else {}
        cfg_path = f"{P['work']}/build_{k}.json"
        live_name = B.load_json(cfg_path).get("live", k) if os.path.exists(cfg_path) else k
        live_path = f"{P['live']}/{live_name}.html"
        live = B.read_text(live_path) if os.path.exists(live_path) else ""
        items = scan(B.read_text(export), P)
        if not items:
            continue
        out(f"\n== {k}")
        live_latex = {it["locator"]: it["latex"] for it in scan(B.normalise_entities(live))} if live.strip() else {}
        handled = [e.get("img", "") for e in spec.get("equations", []) if e.get("img")]
        for it in items:
            size = f"{it['w']}x{it['h']}" if it["w"] and it["h"] else "size ?"
            before, after = it["context"]
            if it["kind"] == "equation":
                state = "CANVAS EQUATION" + (f", PROBLEM: {it['problem']}" if it["problem"] else "")
            elif it["kind"] in CONVERTIBLE:
                in_spec = any(loc and loc in it["tag"] for loc in handled)
                missing += not in_spec
                if in_spec:
                    state = "in spec"
                elif it["kind"] == "symbol":
                    state = f"READY, type it as text: {it['text']}"
                else:
                    state = "READY" if not it["problem"] else "NEEDS LATEX"
                if it["kind"] == "picture":
                    state = "PICTURE that still displays, alt is raw LaTeX; " + state
                if it["locator"] in live_latex and live_latex[it["locator"]] != it["latex"]:
                    state += f", LIVE ALT DIFFERS ({live_latex[it['locator']]!r})"
            else:
                state = "shape only: check whether it is an equation"
            out(f"  [{state}] {it['locator']} {size}")
            if it["kind"] != "symbol" and (it["latex"] or it["suggestion"]):
                out(f"      LaTeX: {it['latex'] or it['suggestion']}" + ("   (suggested repair)" if it["suggestion"] else ""))
            if it["problem"] and it["kind"] in CONVERTIBLE:
                out(f"      alt problem: {it['problem']}")
            if it["damaged"]:
                out(f"      read the equation from the picture: {it['file'] or B.img_attrs(it['tag']).get('src', '')}")
            for w in it["lint"]:
                out(f"      check: {w}")
            out(f"      ...{before} [IMAGE] {after}...")
        entries = draft_entries(items, spec.get("equations", []))
        if entries:
            out(f"  Add to {spec_path}:\n" + '  "equations": ' + json.dumps(entries, indent=2).replace("\n", "\n  "))
    if missing:
        out(f"\n{missing} picture(s) of equations or symbols, or page(s), not yet handled by a spec's `equations` list.")
    return 1 if missing else 0


def _full_pages(P, key=None):
    if key:
        return [f"{P['full']}/{key}--FULL-PAGE.html"]
    return (sorted(os.path.join(P["full"], f) for f in os.listdir(P["full"]) if f.endswith("--FULL-PAGE.html"))
            if os.path.isdir(P["full"]) else [])


def _lint_lines(latexes, out):
    for latex in dict.fromkeys(latexes):
        for w in B.lint_latex(latex):
            out(f"  check: {latex[:60]}: {w}")


def verify_pages(mod, key=None, refresh=False, fetch=None, out=print):
    P = B.paths(mod)
    latexes = []
    for p in _full_pages(P, key):
        if not os.path.exists(p):
            out(f"  MISSING {p}: build the full page first"); return 1
        latexes += B.page_equations(B.read_text(p))
    if not latexes:
        out("No equation images on the built full page(s)."); return 0
    code, _ = verify_all(latexes, refresh, fetch, out)
    _lint_lines(latexes, out)
    return code


# --- the equation checkers' worksheet and sign-off -------------------------------------------------
def review_items(export_html, spec, full_html=None, P=None):
    """What the equation checkers check on one page, in page order: every picture the spec's
    `equations` list converts (from the export HTML), then every other equation on the built page
    (written as [[eq: ...]] in the spec, or already on the page)."""
    entries = [e for e in spec.get("equations", []) if e.get("img")]
    items = []
    for m in B.IMG_TAG.finditer(export_html or ""):
        ent = next((e for e in entries if e["img"] in m.group(0)), None)
        if not ent:
            continue
        a = B.img_attrs(m.group(0))
        latex = B.clean_latex(ent["latex"], "spec")[0] if ent.get("latex") is not None else None
        items.append(dict(kind="symbol" if ent.get("text") is not None else "equation", locator=B.img_locator(a),
                          old_src=a.get("src", ""), old_alt=a.get("alt"), file=export_file(a.get("src"), P),
                          latex=latex, text=ent.get("text"), note=ent.get("_check") or ent.get("_note"),
                          context=_context(export_html, m.start(), m.end()),
                          lint=B.lint_latex(latex) if latex else []))
    done = {i["latex"] for i in items if i["latex"]}
    for m in B.IMG_TAG.finditer(full_html or ""):
        a = B.img_attrs(m.group(0))
        latex = a.get("data-equation-content")
        if B.is_equation_image(a) and latex not in done:
            done.add(latex)
            items.append(dict(kind="other", locator=None, old_src=None, old_alt=None, file=None, latex=latex,
                              text=None, note=None, context=_context(full_html, m.start(), m.end()),
                              lint=B.lint_latex(latex)))
    return items


def assign_keys(page_key, items):
    """Give each review item a stable key, "<page key>/<locator>" (#n for a repeat on the page; an
    equation with no picture is named by its LaTeX's hash), so anchors, ticks and verdicts survive
    rebuilds in which items are added or removed."""
    seen = {}
    for it in items:
        loc = it.get("locator") or ("eq-" + hashlib.sha1((it.get("latex") or "").encode()).hexdigest()[:8])
        seen[loc] = seen.get(loc, 0) + 1
        it["key"] = f"{page_key}/{loc}" + (f"#{seen[loc]}" if seen[loc] > 1 else "")
    return items


def worksheet(pages, title, cache=None, reviews=None):
    """Markdown for the equation checkers. pages: [(page name, review_items(...)), ...]."""
    cache = load_cache() if cache is None else cache
    reviews = load_reviews() if reviews is None else reviews
    n_eq = sum(1 for _, its in pages for i in its if i["latex"])
    n_txt = sum(1 for _, its in pages for i in its if i["kind"] == "symbol")
    out = [f"# Equation check worksheet: {title}", "",
           f"Made by equations.py on {datetime.date.today().isoformat()}: {n_eq} equation(s) and {n_txt} "
           f"symbol(s) typed as text. Check every item as prompts/2-verification-review.md (\"Equation "
           f"checkers\") describes, and report OK / FIX (with the corrected LaTeX) / NOTE for each, by number.", ""]
    k = 0
    for name, items in pages:
        if not items:
            continue
        out += [f"## {name}", ""]
        for it in items:
            k += 1
            before, after = it["context"]
            what = {"equation": "Equation converted from a picture", "symbol": "Symbol picture typed as text",
                    "other": "Equation already on the page or written in the spec"}[it["kind"]]
            out.append(f"### {k}. {what}" + (f" (`{it['locator']}`)" if it["locator"] else ""))
            if it.get("key"):
                out.append(f"- **Key:** `{it['key']}`")
            out.append(f"- **Where:** ...{before} **[HERE]** {after}...")
            if it["old_src"] is not None:
                out.append(f"- **Old picture:** `{it['old_src']}`" + (f"; open the file: `{it['file']}`" if it["file"] else
                                                                       " (no copy on disk; the alt is all there is)"))
                out.append(f"- **Its alt text, as stored:** `{it['old_alt']}`")
            if it["kind"] == "symbol":
                out.append(f"- **Typed as:** `{it['text']}`")
            else:
                st = status(it["latex"], cache)
                out.append(f"- **LaTeX:** `{it['latex']}`")
                out.append(f"- **Renders at:** {render_url(it['latex'])} (verified: {st}; "
                           f"reviewed: {'yes' if reviewed(it['latex'], reviews) else 'no'})")
                out.append("- **Automatic checks:** " + ("none raised" if not it["lint"] else ""))
                out += [f"  - {w}" for w in it["lint"]]
            if it.get("note"):
                out.append(f"- **Note:** {it['note']}")
            out.append("")
    return "\n".join(out)


# --- sheets (equation_sheet.py renders them) --------------------------------------------------------
RETIRED_SRC = re.compile(r'/files/tex/[0-9a-f]{8,}\.(?:png|gif)', re.I)


def sheet_card(it, num, verified, picture_src=None, reviewed_rec=None, verdict=None, mode="review"):
    """One equation_sheet card for a review item (review_items / assign_keys). picture_src: where the
    sheet can load the old picture from, when a copy exists."""
    latex, src = it.get("latex"), it.get("old_src")
    if src is None:
        old_label, old_html, old_meta, working = ("Before", "<em>No picture: an equation written in the spec, "
                                                  "or one already on the page.</em>", "", True)
    elif picture_src:
        old_label, working = "Old picture (it still displays)", True
        old_html = f'<img src="{html.escape(picture_src)}" alt="">'
        old_meta = f'picture <code>{html.escape(it["locator"] or "")}</code>'
    else:
        gone = bool(RETIRED_SRC.search(src))
        old_label, working = ("Old picture (on the retired site, no longer loads)" if gone else "Old picture"), False
        old_html = f'<code>{html.escape(it.get("old_alt") or "")}</code>'
        old_meta = f'picture <code>{html.escape(it["locator"] or "")}</code>; its alt text, as stored, is shown'
    if it["kind"] == "symbol":
        new_label, new_html = "Typed as text", f'<span class="sym-new" style="font-size:1.4em">{it["text"]}</span>'
        tag, tag_label = "converted", "Symbol typed as text"
    else:
        new_label, new_html = "Canvas equation", B.eq_tag(latex, "mockup")
        tag, tag_label = (("converted", "Converted from a picture") if it["kind"] != "other" else
                          ("new", "Written in the spec, or already on the page"))
    notes = [("fixnote soft", html.escape(it["note"]))] if it.get("note") else []
    return dict(key=it["key"], num=num, tag=tag, tag_label=tag_label, optional=False, context=it.get("context"),
                cells="show", old_label=old_label, old_html=old_html, old_meta=old_meta, old_working=working,
                new_label=new_label, new_html=new_html, verified=verified if latex else None, notes=notes,
                latex=latex, snippet=B.eq_tag(latex, "fullpage") if latex else None, lint=it.get("lint") or [],
                reviewed=reviewed_rec, verdict=verdict)


def _module_items(P, keys):
    pages = []
    for k in keys:
        export = f"{P['work']}/{k}.html"
        spec_path = f"{P['specs']}/{k}.json"
        spec = B.load_json(spec_path) if os.path.exists(spec_path) else {}
        full = f"{P['full']}/{k}--FULL-PAGE.html"
        items = review_items(B.read_text(export) if os.path.exists(export) else "", spec,
                             B.read_text(full) if os.path.exists(full) else "", P)
        pages.append((k, assign_keys(f"{P['slug']}/{k}", items)))
    return pages


def module_sheet(mod, pages, P, cache=None, reviews=None):
    """Write <deliver>/changes-highlighted/equations.html (the whole module) and return its path."""
    import equation_sheet as S
    cache = load_cache() if cache is None else cache
    reviews = load_reviews() if reviews is None else reviews
    num, out_pages = 0, []
    for k, items in pages:
        cards = []
        for it in items:
            num += 1
            src = it.get("old_src") or ""
            pic = (B.EXPORT_REL + re.sub(r'\?.*$', '', src[len("viewer/files/"):])
                   if src.startswith("viewer/files/") and it.get("file") else None)
            latex = it.get("latex")
            cards.append(sheet_card(it, num, status(latex, cache) if latex else None, pic,
                                    reviews.get(latex) if latex and reviewed(latex, reviews) else None))
        out_pages.append(dict(title=k, key=f"{P['slug']}/{k}", cards=cards,
                              sub=f'<a href="{html.escape(k)}--CHANGES.html">difference page (redline)</a> &middot; '
                                  f'<a href="../full-page/{html.escape(k)}--FULL-PAGE.html">paste-ready page</a>'))
    eqs = [c for p in out_pages for c in p["cards"] if c["latex"]]
    n_ver = sum(1 for c in eqs if c["verified"] == "ok"); n_rev = sum(1 for c in eqs if c["reviewed"])
    intro = (f'<p class="lede">Every equation and typed symbol in module {html.escape(str(mod))}: the old picture beside what '
             f'Canvas will draw, the words around it, the automatic checks, and whether it is verified and reviewed. '
             f'The numbers match the equation checkers\' worksheet (<code>_work/{html.escape(P["slug"])}/equations-review.md</code>), '
             f'and each equation on the difference pages links here.</p>'
             f'<div class="box"><ul><li>{len(eqs)} equation(s): {n_ver} verified against Canvas, {n_rev} recorded as reviewed '
             f'(<code>equations.py approve</code>; the gate refuses the rest).</li>'
             f'<li>{num - len(eqs)} symbol picture(s) typed as text.</li></ul></div>')
    path = f"{P['deliver']}/changes-highlighted/equations.html"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(S.render(f"Module {mod} equations", intro, out_pages, "review"))
    return path


def review(mod, key=None, out=print):
    P = B.paths(mod)
    all_pages = _module_items(P, _page_keys(P))
    pages = [pg for pg in all_pages if not key or pg[0] == key]
    n = sum(len(i) for _, i in pages)
    if not n:
        out("No equations or symbol pictures to review."); return 0
    path = f"{P['work']}/equations-review.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(worksheet(pages, f"module {mod}" + (f", {key}" if key else "")) + "\n")
    sheet = module_sheet(mod, all_pages, P)
    out(f"Wrote {path} ({n} item(s)). Give it to the two equation checkers (prompts/2-verification-review.md).")
    out(f"Wrote {sheet} (the module's equations sheet).")
    return 0


def approve(mod, key=None, by=None, notes=None, out=print):
    """Record every equation on the built full pages as reviewed. Run after the checkers' findings are
    fixed, the pages rebuilt and `verify` passes. notes: {latex: "the checkers' finding"}, kept with
    each record and shown on the module's equations sheet."""
    if not by:
        out('Say who checked them: approve <module> [key] --by "<names>"'); return 2
    P = B.paths(mod)
    found = {}
    for p in _full_pages(P, key):
        if not os.path.exists(p):
            out(f"  MISSING {p}: build the full page first"); return 1
        name = f"{P['slug']}/{os.path.basename(p)[:-len('--FULL-PAGE.html')]}"
        for latex in B.page_equations(B.read_text(p)):
            found.setdefault(latex, set()).add(name)
    if not found:
        out("No equation images on the built full page(s)."); return 0
    cache = load_cache()
    bad = [x for x in found if status(x, cache) != "ok"]
    if bad:
        out("Not approved: verify these first (equations.py verify), and fix any that fail:")
        for x in bad:
            out(f"  {status(x, cache):10}  {x}")
        return 1
    notes = notes or {}
    for x in notes:
        if x not in found:
            out(f"  note ignored (no such equation on the built pages): {x}")
    reviews = load_reviews()
    today = datetime.date.today().isoformat()
    for latex, names in found.items():
        prev = set(reviews.get(latex, {}).get("pages", []))
        reviews[latex] = {"verdict": "ok", "by": by, "date": today, "pages": sorted(prev | names)}
        if notes.get(latex):
            reviews[latex]["note"] = notes[latex]
        out(f"  approved  {latex}")
        for w in B.lint_latex(latex):
            out(f"            check (accepted by the reviewers): {w}")
    save_reviews(reviews)
    out(f"\n{len(found)} equation(s) recorded as reviewed by {by} in {review_path()}.")
    if _page_keys(P):
        out(f"Updated {module_sheet(mod, _module_items(P, _page_keys(P)), P, cache, reviews)}.")
    return 0


def _take(args, flag, has_value=True):
    if flag not in args:
        return None
    i = args.index(flag)
    val = (args[i + 1] if i + 1 < len(args) else None) if has_value else True
    del args[i:i + (2 if has_value else 1)]
    return val


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    refresh = bool(_take(args, "--refresh", False))
    no_verify = bool(_take(args, "--no-verify", False))
    by, notes_file, out_dir = _take(args, "--by"), _take(args, "--notes"), _take(args, "--out")
    has_host, host = "--host" in args, _take(args, "--host")
    cmds = ("sweep", "verify", "review", "approve", "fixsheet", "check-pasted")
    if len(args) < 2 or args[0] not in cmds:
        print(__doc__); return 2
    if has_host and args[0] not in ("fixsheet", "check-pasted"):
        print("--host is for fixsheet and check-pasted; a project sets CANVAS_HOST in scripts/build_lib.py."); return 2
    if has_host and not host:
        print("--host needs your Canvas's host, e.g. --host school.instructure.com"); return 2
    if args[0] == "fixsheet":
        import equation_fix
        if not out_dir:
            print("fixsheet needs --out <folder>"); return 2
        return equation_fix.fixsheet(args[1], out_dir, verify=not no_verify, host=host)
    if args[0] == "check-pasted":
        import equation_fix
        return equation_fix.check_pasted(args[1], args[2] if len(args) > 2 else None, host=host)
    cmd, mod, key = args[0], args[1], (args[2] if len(args) > 2 else None)
    if cmd == "sweep":
        return sweep(mod, key)
    if cmd == "review":
        return review(mod, key)
    if cmd == "approve":
        notes = B.load_json(notes_file) if notes_file else None
        return approve(mod, key, by, notes)
    return verify_pages(mod, key, refresh)


if __name__ == "__main__":
    sys.exit(main())
