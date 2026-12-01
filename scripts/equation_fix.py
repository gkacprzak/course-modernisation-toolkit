#!/usr/bin/env python3
"""Fix a whole course's equations by hand in Canvas, from its export alone: no project, no live HTML.

  python3 scripts/equations.py fixsheet <path/to/viewer/course-data.js> --out <folder> [--host <canvas host>] [--no-verify]
  python3 scripts/equations.py check-pasted <folder> [pasted file or folder] [--host <canvas host>]

Why: the normal workflow rebuilds whole pages from live HTML and pastes them back. A page rebuilt from an
export cannot be pasted back safely (the export rewrites image and file links, pages can point at other
courses, and it may be out of date), so this mode replaces only the equations, by hand, in Canvas.

fixsheet reads every content page of the export (read-only), finds every picture of an equation or
symbol (equations.scan), and writes into <folder>:
  index.html          the fix sheet: one card per picture (symbols grouped by paragraph) with the old
                      picture beside what Canvas will draw, the LaTeX and HTML to paste (copy buttons), the
                      automatic checks, the equation checkers' verdicts, sentence edits, and a tick-box
  pages/<slug>/       today.html, after.html, changes.html: each whole page now, fixed, and as a redline
  worksheet.md        the equation checkers' worksheet (prompts/4-equation-fix-sheet.md)
  decisions.json      every decision, made on the first run from the sweep's drafts and kept on reruns:
      "pictures":  {"<locator>": {"latex": "..." | "text": "~", "why": "...", "skip": true,
                                  "confirmed": true, "content": true|false, "_check": "..."}}
                    (one per picture: the same picture is the same equation on every page)
      "sentences": [{"page": "<title or page slug>", "find": "...", "replace": "...", "near": "<locator>",
                     "label": "..."}]   (find: plain words, no markup, occurring once on the page)
      "verdicts":  {"<item key>": {"verdict": "OK|FIXED|FIX|DECIDE|NOTE", "note": "..."}}   (item keys are
                    in worksheet.md; a card of several symbols shows the most serious of its items)
      "host":      the course's Canvas host, kept when fixsheet is given --host. Canvas draws the
                    equations from it, and a page copied out of Canvas names it in each equation's address,
                    so check-pasted uses it too. Without it, build_lib.CANVAS_HOST is used.
  _work/equations_verified.json   which LaTeX Canvas has drawn (each string is fetched once)
A decisions.json that cannot be used (not valid JSON, a key given twice, an entry of the wrong kind) stops
fixsheet and check-pasted with exit 2 and the line or entry at fault; the file is left exactly as it is.
An entry with no LaTeX, LaTeX or text the toolkit refuses, or a "_check" not marked "confirmed": true, is
shown as NEEDS YOU. A picture that still displays (kept in the course files) is optional unless its
equation's content changes (the LaTeX differs from the old alt beyond spacing, fonts, and braces
that group nothing, or the entry says "content": true) or a sentence edit sits beside it. Exit 1 while
anything needs you, Canvas cannot draw an equation, an equation could not be verified (unless
--no-verify), or a sentence edit is not usable. The summary line also counts the cards without a
checkers' verdict and those still FIX or DECIDE: hand the sheet over only when both are 0.

check-pasted is the after-paste check, for the sheet's Canvas (--host: another, for that check only).
Copy a fixed page's HTML out of Canvas (Edit, then </>) into <folder>/pasted/<slug>.html (each page on the
sheet names its file) and run it: it reports any old picture still there (a picture marked optional may
stay), any expected equation missing or inconsistent, any typed symbol missing, and any sentence edit not
made, writes pasted-check.json, and refreshes the sheet so the page shows the result.
"""
import collections, contextlib, datetime, html, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B
import equations as E
import equation_sheet as S
from build_redline import Redline
from extract_pages import slugify

DECISIONS, PASTED = "decisions.json", "pasted-check.json"
SEVERITY = ["FIX", "DECIDE", "NOTE", "FIXED", "OK"]


# --- reading the export and the decisions ----------------------------------------------------------
def load_export(export_js):
    raw = B.read_text(export_js)
    data = json.loads(raw[raw.index("{"):].rstrip().rstrip(";"))
    pages, slugs = [], collections.Counter()
    for m in data.get("modules", []):
        for it in m.get("items", []):
            if it.get("type") == "WikiPage" and it.get("content"):
                slug = slugify(it["title"])
                slugs[slug] += 1
                slug = slug if slugs[slug] == 1 else f"{slug}-{slugs[slug]}"
                pages.append(dict(module=m.get("name", ""), title=it["title"], slug=slug, html=it["content"]))
    return data.get("title", ""), pages


class DecisionsError(Exception):
    """decisions.json is there but cannot be used. It is then left exactly as it is: drafting afresh would
    save over every edit in it."""


def _once(pairs):
    """json object_pairs_hook: a key given twice (a second entry added instead of the first edited) would
    silently lose one of them."""
    d = {}
    for k, v in pairs:
        if k in d:
            raise DecisionsError(f'"{k}" appears twice: keep one entry for it')
        d[k] = v
    return d


def load_decisions(out_dir):
    """decisions.json with its three parts; empty before the first run (no file yet). DecisionsError if
    the file cannot be read, is not valid JSON, repeats a key, or is not shaped as the module docstring
    shows (each entry an object, its words in quotes)."""
    path = os.path.join(out_dir, DECISIONS)
    try:
        with open(path, encoding="utf-8-sig") as f:             # -sig: a byte-order mark (Notepad) is fine
            d = json.loads(f.read(), object_pairs_hook=_once)
    except FileNotFoundError:
        d = {}
    except DecisionsError as e:
        raise DecisionsError(f"{path}: {e}; nothing was changed.")
    except ValueError as e:
        raise DecisionsError(f"{path} is not valid JSON: {e}. Correct it and run again; nothing was changed.")
    except OSError as e:
        raise DecisionsError(f"{path} could not be read ({e}); nothing was changed.")
    if not isinstance(d, dict):
        raise DecisionsError(f"{path} must hold one JSON object, {{...}}; nothing was changed.")
    for k, v in (("pictures", {}), ("sentences", []), ("verdicts", {})):
        d.setdefault(k, v)
        if not isinstance(d[k], type(v)):
            shape = "a list, [...]" if isinstance(v, list) else "an object, {...}"
            raise DecisionsError(f'"{k}" in {path} must be {shape}; nothing was changed.')
    entries = ([(f'the picture "{k}"', e, ("latex", "text", "why", "_check")) for k, e in d["pictures"].items()]
               + [(f"sentence edit {i}", e, ("page", "find", "replace", "near", "label"))
                  for i, e in enumerate(d["sentences"], 1)]
               + [(f'the verdict for "{k}"', e, ("verdict", "note")) for k, e in d["verdicts"].items()])
    for what, e, words in entries:
        if not isinstance(e, dict):
            raise DecisionsError(f"{what} in {path} must be an object, {{...}}; nothing was changed.")
        for w in words:
            if e.get(w) is not None and not isinstance(e[w], str):
                raise DecisionsError(f'"{w}" of {what} in {path} must be words in quotes; nothing was changed.')
    return d


# --- the Canvas host -------------------------------------------------------------------------------
def host_of(value):
    """The host in a --host value: "school.instructure.com", or an address copied from the browser. None if
    there is none."""
    if not isinstance(value, str):                      # a number or true typed into decisions.json
        return None
    v = re.split(r"[/?#]", re.sub(r"^https?://", "", value.strip(), flags=re.I))[0]
    return v.lower() if re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(:\d+)?", v) else None


def sheet_host(out_dir):
    """The host the sheet keeps (decisions.json, from fixsheet --host), else build_lib.CANVAS_HOST, and
    where it came from; (None, problem) if decisions.json holds something that is not a host."""
    kept = load_decisions(out_dir).get("host")
    if not kept:
        return B.CANVAS_HOST, "CANVAS_HOST in build_lib.py; --host sets another"
    if not host_of(kept):
        return None, (f'the "host" in {DECISIONS} is not a Canvas host: {kept!r}. Correct it (e.g. '
                      f'school.instructure.com), or run fixsheet with --host')
    return host_of(kept), DECISIONS


@contextlib.contextmanager
def canvas_host(host):
    """B.CANVAS_HOST is `host` for one command (Canvas's renderer, the cache and the equation-tag check all
    read it), and what it was afterwards."""
    saved, B.CANVAS_HOST = B.CANVAS_HOST, host
    try:
        yield
    finally:
        B.CANVAS_HOST = saved


def _bad_host(host, out):
    out(f"--host takes your Canvas's host, as in the browser's address bar (e.g. school.instructure.com), "
        f"not {host!r}.")
    return 2


def _save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _text(h):
    return _norm(html.unescape(re.sub(r"<[^>]+>", " ", h or "")).replace("\xa0", " "))


def draft(it):
    """The first decision for a picture: the sweep's draft entry, without its img/expect."""
    ent = E.draft_entries([dict(it, tag=it["tag"])])[0]
    return {k: v for k, v in ent.items() if k not in ("img", "expect")}


def _signature(latex):
    """LaTeX with what only changes how it is drawn taken out (spacing, braces, fonts, sizes, arrow
    spelling), so two strings that say the same thing compare equal."""
    t = latex or ""
    t = re.sub(r'\\(?:displaystyle|textstyle|left|right|rm|mathrm|textrm|text|mathit|mbox|quad|qquad)(?![a-zA-Z])', ' ', t)
    t = re.sub(r'\\[,!;: ]|~', ' ', t)
    t = re.sub(r'\\(?:to|longrightarrow)(?![a-zA-Z])', r'\\rightarrow', t)
    t = re.sub(r'(\\[a-zA-Z]+)\s+(?=[a-zA-Z])', lambda m: m.group(1) + "\x00", t)   # \nu x stays two tokens
    t = re.sub(r'\s+', '', t)
    # braces that change nothing: empty ones, and ones around a single token ({1}, {+}, {\nu}); braces
    # around more than one token group it (\sqrt{2GM/R} is not \sqrt{2GM}/R), so they stay
    prev = None
    while prev != t:
        prev, t = t, re.sub(r'\{\}|\{(\\[a-zA-Z]+|[^{}\\])\}', lambda m: m.group(1) or '', t)
    return t


def resolve(it, d):
    """What a picture's decision says: dict(skip, latex, text, problem, needs, changed)."""
    r = dict(skip=bool(d.get("skip")), latex=None, text=None, problem=None, needs=False, changed=False,
             rendering=False)
    if r["skip"]:
        return r
    if d.get("text") is not None:
        r["text"], r["problem"] = d["text"], B.check_symbol_text(d["text"])
    elif d.get("latex"):
        r["latex"], r["problem"] = B.clean_latex(d["latex"], "spec")
    else:
        r["problem"] = "no LaTeX yet"
    r["needs"] = bool(r["problem"]) or (bool(d.get("_check")) and not d.get("confirmed"))
    differs = bool(r["latex"] and it["latex"] and _norm(r["latex"]) != _norm(it["latex"]))
    content = d.get("content")
    r["changed"] = bool(r["latex"] and it["latex"] and (content if content is not None
                                                        else _signature(r["latex"]) != _signature(it["latex"])))
    r["rendering"] = differs and not r["changed"]          # drawn better, same equation
    return r


def sentence_edits(dec, pages):
    """{page slug: [edit]} for the decisions' sentence edits, each with "problem" (None when usable).
    "page" is the page's title, or its slug when two pages share a title."""
    slugs = {pg["slug"]: pg for pg in pages}
    by_title = collections.defaultdict(list)
    for pg in pages:
        by_title[pg["title"]].append(pg)
    out = collections.defaultdict(list)
    for ed in dec.get("sentences", []):
        ed, target, find = dict(ed, problem=None), ed.get("page"), ed.get("find") or ""
        matches = by_title.get(target, [])
        pg = slugs.get(target) or (matches[0] if len(matches) == 1 else None)
        if not pg:
            ed["problem"] = (f'{len(matches)} pages are titled "{target}": name the page by its slug instead'
                             if matches else f'no page titled "{target}" in the export')
        elif not find or "<" in find or ">" in find:
            ed["problem"] = "the words to find must be plain text, with no markup inside them"
        elif pg["html"].count(find) != 1:
            ed["problem"] = (f"these words occur {pg['html'].count(find)} times in the page's HTML, not once: "
                             f"quote a longer, exact passage (no markup inside it)")
        out[pg["slug"] if pg else None].append(ed)
    return out


def _symbol_paragraphs(pg, conv):
    """{(start, end) of a paragraph: [symbol items in it]} for the symbol pictures that will be typed."""
    groups = {}
    for it in conv:
        if it["kind"] == "symbol" and not it["res"]["skip"] and not it["res"]["needs"]:
            groups.setdefault(block_of(pg["html"], it["start"], it["end"]), []).append(it)
    return groups


def _typed(pg, block, ts, mark=False):
    """The paragraph's HTML with its symbol pictures replaced by their characters."""
    bs, be = block
    c = pg["html"][bs:be]
    for t in sorted(ts, key=lambda t: -t["start"]):
        txt = t["res"]["text"]
        c = c[:t["start"] - bs] + (f'<span class="sym-new">{txt}</span>' if mark else txt) + c[t["end"] - bs:]
    return c


def symbol_windows(pg, block, ts):
    """[(character, words before, regex)] for each symbol in a paragraph: the few characters before and after
    it in the paragraph as it should read. Neighbouring symbols are optional in the pattern, so one missing
    symbol is reported on its own, and whitespace may differ (a tag reads as a space)."""
    out = []
    for t in ts:
        marks = {}
        others = []
        for k, x in enumerate(ts):
            if x is t:
                continue
            m = chr(0xE000 + k)
            marks[m] = html.unescape(x["res"]["text"])
            others.append(dict(x, res=dict(x["res"], text=m)))
        text = _text(_typed(pg, block, others + [dict(t, res=dict(t["res"], text="\uE100"))]))
        i = text.find("\uE100")
        ch = html.unescape(t["res"]["text"])
        def flex(w):
            return r"\s*".join(f"(?:{re.escape(marks[c])})?" if c in marks else re.escape(c)
                               for c in w.replace(" ", ""))
        before, after = text[max(0, i - 8):i], text[i + 1:i + 5]
        shown = "".join(marks.get(c, c) for c in before)
        out.append((ch, shown, flex(before) + r"\s*" + re.escape(ch) + r"\s*" + flex(after)))
    return out


def block_of(c, s, e):
    """(start, end) of the paragraph-level element around c[s:e]."""
    opens = list(re.finditer(r'<(p|li|h[1-6]|td|div|figcaption)\b[^>]*>', c[:s]))
    if not opens:
        return s, e
    m = opens[-1]
    close = c.find(f"</{m.group(1)}>", e)
    return (m.start(), close + len(m.group(1)) + 3) if close != -1 else (s, e)


# --- building the sheet --------------------------------------------------------------------------
def _local(c, files_rel):
    c = re.sub(r'\?canvas_download=1(?:&amp;canvas_qs_wrap=1)?', '', c)
    return (c.replace('src="viewer/files/', f'src="{files_rel}').replace('href="viewer/files/', f'href="{files_rel}')
             .replace(' data-decorative="true"', ''))


def _worst(vs):
    vs = [v for v in vs if v]
    if not vs:
        return None
    vs.sort(key=lambda v: SEVERITY.index(v.get("verdict", "OK").upper()) if v.get("verdict", "OK").upper() in SEVERITY else 9)
    notes = list(dict.fromkeys(v.get("note", "") for v in vs if v.get("note")))
    return {"verdict": vs[0].get("verdict", "?"), "note": " ".join(notes)}


def _shell(kind, page, body, files_rel):
    colour, label = {
        "today": ("#7a1c12", "TODAY: the page as in the export. Pictures on the retired SAO CMS are broken for students."),
        "after": ("#0b3d5c", "AFTER: every decided equation, symbol and sentence edit applied (equations ringed blue)."),
        "changes": ("#5a1e02", "CHANGES: the redline. OLD IMAGE shows the old picture's alt text struck through; what "
                               "replaces it is ringed blue."),
    }[kind]
    nav = " &middot; ".join(f'<a href="{h}">{t}</a>' for t, h in (("today", "today.html"), ("after", "after.html"),
                                                                   ("changes", "changes.html"), ("fix sheet", "../../index.html")))
    return f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{kind.upper()}: {html.escape(page['title'])}</title><style>
 body {{ font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; line-height:1.6; color:#1a1a1a; background:#f4f4f6; margin:0; }}
 .wrap {{ max-width:840px; margin:0 auto; padding:20px 20px 90px; background:#fff; }}
 .banner {{ color:#fff; padding:10px 16px; font-size:14px; position:sticky; top:0; z-index:5; }} .banner a {{ color:#ffd75e; }}
 h2 {{ font-size:1.6em; color:#0b3d5c; }} h3 {{ font-size:1.2em; color:#134c73; }} img {{ max-width:100%; }}
 figure {{ margin:14px auto; text-align:center; }} figure img {{ max-height:380px; width:auto; height:auto; border-radius:6px; }}
 table {{ border-collapse:collapse; margin:10px auto; }} td,th {{ border:1px solid #ccc; padding:4px 8px; }}
 img.teximage {{ outline:2px dashed #c0271a; outline-offset:2px; min-width:14px; min-height:18px; }}
 img.equation_image {{ outline:2px solid #1560d4; outline-offset:3px; border-radius:2px; }}
 ins {{ color:#0b48b3; background:#e5eeff; text-decoration:none; }} del {{ color:#b31a0b; background:#ffe7e3; }}
 .eq-old {{ color:#b31a0b; background:#ffe7e3; padding:0 3px; border-radius:3px; }} .eq-old code {{ text-decoration:line-through; font-size:.85em; }}
 .eq-old .rtag {{ background:#c0271a; color:#fff; font-size:9px; font-weight:700; padding:0 4px; border-radius:3px; }}
 .eq-new {{ outline:2px solid #1560d4; outline-offset:2px; border-radius:3px; }}
</style></head><body>
<div class="banner" style="background:{colour}"><strong>{html.escape(page['module'])} / {html.escape(page['title'])}</strong><br>{label}<br>{nav}</div>
<div class="wrap">
{_local(body, files_rel)}
</div></body></html>"""


def build(export_js, out_dir, verify=True, fetch=None, out=print, host=None):
    """Write the sheet, the page views, the worksheet and decisions.json. Returns the exit code. With `host`
    (already checked by host_of), the sheet is for that Canvas and keeps it; without, for the sheet's own
    (sheet_host)."""
    with canvas_host(host or sheet_host(os.path.abspath(out_dir))[0] or B.CANVAS_HOST):
        return _build(export_js, out_dir, verify, fetch, out, keep_host=bool(host))


def _build(export_js, out_dir, verify, fetch, out, keep_host):
    export_js, out_dir = os.path.abspath(export_js), os.path.abspath(out_dir)
    files = os.path.join(os.path.dirname(export_js), "files")
    course, pages = load_export(export_js)
    os.makedirs(out_dir, exist_ok=True)
    dec = load_decisions(out_dir)
    dec["export"] = export_js
    if keep_host:
        dec["host"] = B.CANVAS_HOST
    pasted = {}
    try:
        pasted = B.load_json(os.path.join(out_dir, PASTED))
    except (OSError, ValueError):
        pass

    # 1. every picture on every page, with its decision (drafted on the first run, kept after); a page with
    #    no pictures still gets a section when a sentence edit is decided for it
    sentences = sentence_edits(dec, pages)
    figures, work = [], []
    for pg in pages:
        items = E.scan(pg["html"], files=files)
        spans = [(m.start(), m.end(), m.group(0)) for m in B.IMG_TAG.finditer(pg["html"])]
        j, conv = 0, []
        for it in items:
            while spans[j][2] != it["tag"]:
                j += 1
            it["start"], it["end"] = spans[j][0], spans[j][1]
            j += 1
            if it["kind"] == "shape":
                figures.append((pg, it))
            elif it["kind"] in E.CONVERTIBLE:
                if it["locator"] not in dec["pictures"]:
                    dec["pictures"][it["locator"]] = draft(it)
                it["res"] = resolve(it, dec["pictures"][it["locator"]])
                conv.append(it)
        if conv or sentences.get(pg["slug"]):
            work.append((pg, conv))
    _save_json(os.path.join(out_dir, DECISIONS), dec)


    # 3. verification (each LaTeX once, cached in <out>/_work)
    saved, B.BASE = B.BASE, out_dir
    try:
        latexes = list(dict.fromkeys(it["res"]["latex"] for _, conv in work for it in conv
                                     if it["res"]["latex"] and not it["res"]["skip"]))
        if verify and latexes:
            E.verify_all(latexes, fetch=fetch, out=lambda *a: None)
        cache = E.load_cache()
    finally:
        B.BASE = saved
    state = lambda x: E.status(x, cache) if x in cache else ("unverified" if verify else "unchecked")

    # 4. cards, page views and the worksheet
    files_rel_sheet = os.path.relpath(files, out_dir).replace(os.sep, "/") + "/"
    sheet_pages, sheet_items, num = [], [], 0
    counts = collections.Counter()
    for pg, conv in work:
        items = [dict(kind="symbol" if it["res"]["text"] is not None else "equation", locator=it["locator"],
                      old_src=B.img_attrs(it["tag"]).get("src", ""), old_alt=B.img_attrs(it["tag"]).get("alt"),
                      file=it["file"], latex=it["res"]["latex"], text=it["res"]["text"], note=None,
                      context=it["context"], lint=B.lint_latex(it["res"]["latex"]) if it["res"]["latex"] else [])
                 for it in conv]
        E.assign_keys(pg["slug"], items)
        for it, rv in zip(conv, items):
            it["key"] = rv["key"]
        page_edits = sentences.get(pg["slug"], [])
        near = {ed.get("near") for ed in page_edits if ed.get("near")}
        groups = _symbol_paragraphs(pg, conv)
        grouped = {id(t) for ts in groups.values() for t in ts}
        cards = [("one", it["start"], [it]) for it in conv if not it["res"]["skip"] and id(it) not in grouped]
        counts["skipped"] += sum(1 for it in conv if it["res"]["skip"])
        cards += [("para", b[0], ts) for b, ts in groups.items()]
        cards.sort(key=lambda u: u[1])
        built = []
        for kind, _, ts in cards:
            num += 1
            built.append(_card(num, kind, pg, ts, dec, near, page_edits, state, files_rel_sheet, counts))
        eq_cards = [c for c in built if c["latex"] is not None or c["tag"] == "needs" and c["cells"] == "show"]
        for i, c in enumerate(eq_cards, 1):
            c["where"] = f"Equation {i} of {len(eq_cards)} on this page"
        # sentence edits with no picture beside them get a card of their own (a tick, and counted to fix)
        loose = [ed for ed in page_edits if not ed.get("near") or ed["near"] not in {t["locator"] for _, _, ts in cards for t in ts}]
        if loose:
            num += 1
            counts["sentence"] += 1
            key = pg["slug"] + "/sentences"
            built.append(dict(key=key, _items=[], num=num, tag="sentence", tag_label="Fix: a sentence on this page",
                              optional=False, context=None, cells="none", notes=[], edits=loose, latex=None,
                              snippet=None, lint=[], verdict=None, no_checkers=True))
        banner = ""
        pc = pasted.get(pg["slug"])
        if pc:
            banner += (f'<div class="banner {"good" if pc.get("ok") else "bad"}">Checked after pasting ({html.escape(pc.get("checked", ""))}): '
                       + ("everything on this page is as the sheet says." if pc.get("ok") else
                          "; ".join(html.escape(x) for x in pc.get("problems", []))) + "</div>")
        sheet_pages.append(dict(title=pg["title"], key=pg["slug"], cards=built, banner=banner,
                                sub=f'{html.escape(pg["module"])} &middot; whole page: <a href="pages/{pg["slug"]}/today.html">today</a> '
                                    f'&middot; <a href="pages/{pg["slug"]}/after.html">after</a> &middot; '
                                    f'<a href="pages/{pg["slug"]}/changes.html">changes</a> &middot; file for the check after fixing: '
                                    f'<code>pasted/{pg["slug"]}.html</code>'))
        card_of = {t["key"]: c["num"] for c in built for t in c["_items"]}
        for rv in items:
            if rv["key"] in card_of and (rv["latex"] or rv["text"] is not None):
                d = dec["pictures"][rv["locator"]]
                check = d.get("_check") if not d.get("confirmed") else None
                rv["note"] = "; ".join(x for x in (f"sheet card {card_of[rv['key']]}", d.get("why"), check) if x)
                sheet_items.append((pg["title"], rv))
        _views(pg, conv, page_edits, out_dir, files)

    by_page = collections.OrderedDict()
    for title, rv in sheet_items:
        by_page.setdefault(title, []).append(rv)
    # the worksheet shows an item as reviewed once the checkers' verdict on it is OK or FIXED
    reviewed = {rv["latex"]: {"verdict": "ok"} for _, rv in sheet_items if rv["latex"] and
                (dec["verdicts"].get(rv["key"]) or {}).get("verdict", "").upper() in ("OK", "FIXED", "NOTE")}
    with open(os.path.join(out_dir, "worksheet.md"), "w", encoding="utf-8") as f:
        f.write(E.worksheet(list(by_page.items()), course or "course", cache=cache, reviews=reviewed) + "\n")

    n_fail = sum(1 for x in latexes if state(x) == "failed")
    n_unver = sum(1 for x in latexes if state(x) == "unverified")
    n_bad_edits = sum(1 for eds in sentences.values() for ed in eds if ed["problem"])
    all_cards = [c for p in sheet_pages for c in p["cards"]]
    n_noverdict = sum(1 for c in all_cards if not c.get("verdict") and not c.get("no_checkers"))
    n_open = sum(1 for c in all_cards if (c.get("verdict") or {}).get("verdict", "").upper() in ("FIX", "DECIDE"))
    intro = _intro(course, counts, latexes, state, dec, pasted, n_bad_edits, all_cards, n_noverdict, n_open)
    footer = _footer(work, figures, dec, sentences.get(None, []))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(S.render(f"{course or 'Course'}: equation fixes", intro, sheet_pages, "fix",
                         store_key="eqfix-" + slugify(course or out_dir), footer_html=footer))
    unver = (f"{n_unver} could not be verified (no network?)" if verify else
             f"{len(latexes) - sum(1 for x in latexes if state(x) == 'ok') - n_fail} not verified (--no-verify)")
    out(f"Wrote {out_dir}/index.html: {num} card(s); {counts['needs']} need you; {n_fail} LaTeX string(s) Canvas "
        f"cannot draw, {unver}; {n_bad_edits} sentence edit(s) with a problem; {n_noverdict} card(s) without a "
        f"checkers' verdict, {n_open} still FIX or DECIDE. Decisions: {out_dir}/{DECISIONS}")
    return 1 if counts["needs"] or n_fail or n_bad_edits or (verify and n_unver) else 0


def _card(num, kind, pg, ts, dec, near, page_edits, state, files_rel, counts):
    it = ts[0]
    d, r = dec["pictures"][it["locator"]], it["res"]
    attrs = B.img_attrs(it["tag"])
    verdict = _worst([dec["verdicts"].get(t["key"]) for t in ts])
    edits = [ed for ed in page_edits if ed.get("near") == it["locator"]]
    if kind == "para":
        block = block_of(pg["html"], it["start"], it["end"])
        para = pg["html"][block[0]:block[1]]
        line = _text(_typed(pg, block, ts))
        rest = B.IMG_TAG.sub("", re.sub(r'^\s*<(p|li|div|td|h[1-6])\b[^>]*>|</(p|li|div|td|h[1-6])>\s*$', '', para))
        chars = " ".join(f'<code class="chip">{t["res"]["text"]}</code>' for t in ts)
        codes = ", ".join(f"<code>{html.escape(loc)}</code>" + (f" &times;{n}" if n > 1 else "")
                          for loc, n in collections.Counter(t["locator"] for t in ts).items())
        tiny = any((t["w"] or 99) <= 3 for t in ts)
        counts["broken" if it["broken"] else "optional"] += 1
        what = ((f'{len(ts)} symbol pictures in this paragraph. Replace each one with its character, in order: {chars}.'
                 if len(ts) > 1 else f'1 symbol picture in this paragraph. Replace it with {chars}.')
                + (" Some are only 1 to 3 px wide, so they are hard to click: put the cursor just after one and press "
                   "Backspace, or use the HTML editor (method B)." if tiny else "")
                + f' In the HTML editor, search for {codes} and replace each whole <code>&lt;img ...&gt;</code> tag '
                  f'with its character.')
        return dict(key=it["key"], _items=ts, num=num, tag="broken" if it["broken"] else "optional",
                    tag_label="Broken: fix" if it["broken"] else "Optional: still displays", optional=not it["broken"],
                    what=f'<div class="what">{what}</div>',
                    context=None, cells="para", old_label="Today", old_html=_local(para, files_rel),
                    old_meta=f"picture code(s): {codes}",
                    new_label="After (typed characters highlighted)", new_html=_local(_typed(pg, block, ts, True), files_rel),
                    verified=None, notes=[], edits=edits, latex=None, snippet=None,
                    copy_line=line if len(line) < 90 and "<" not in rest else None, lint=[], verdict=verdict)
    picture = not it["broken"]
    if r["needs"]:
        tag, label, optional = "needs", "Needs you", False
    elif it["broken"]:
        tag, label, optional = "broken", "Broken: fix", False
    elif r["changed"]:
        tag, label, optional = "fix", "Fix: the equation changes", False
    elif it["locator"] in near:
        tag, label, optional = "sentence", "Fix: the sentence (converting the picture is optional)", False
    else:
        tag, label, optional = "optional", "Optional: still displays", True
    counts[tag] += 1
    notes, alt = [], attrs.get("alt", "")
    if r["needs"]:
        why = r["problem"] if r["problem"] and r["problem"] != "no LaTeX yet" else d.get("_check") or r["problem"]
        notes.append(("fixnote bad", f'<strong>Needs you:</strong> {html.escape(why or "")}. Edit <code>decisions.json</code> '
                                     f'(<code>"{html.escape(it["locator"])}"</code>: write the LaTeX, or add <code>"confirmed": true</code> '
                                     f'once checked), then run fixsheet again.'))
    if it["damaged"] and r["latex"]:
        notes.append(("fixnote", f'<strong>Alt text damaged:</strong> it is cut off at <code>{html.escape(alt)}</code>. '
                                 f'The LaTeX was transcribed from the picture.'))
    elif it["problem"] and not it["damaged"]:
        notes.append(("fixnote", f'<strong>Repaired:</strong> the old site damaged this alt text; the LaTeX is the repair. '
                                 f'As stored:<pre>{html.escape(alt)}</pre>'))
    if r["changed"]:
        replace = " This picture still displays, but it shows the old equation, so replace it." if picture else ""
        notes.append(("fixnote", f'<strong>Corrected (the equation changes):</strong> '
                                 f'{html.escape(d.get("why") or "the LaTeX differs from the old alt text")}.'
                                 f'{replace} The old alt text had <code>{html.escape(it["latex"])}</code>'))
    elif r["rendering"]:
        notes.append(("fixnote", f'<strong>Corrected (how it is drawn, not what it says):</strong> '
                                 f'{html.escape(d.get("why") or "spacing or fonts")}. The old alt text had '
                                 f'<code>{html.escape(it["latex"])}</code>'))
    elif d.get("why"):
        notes.append(("fixnote", f'<strong>Note:</strong> {html.escape(d["why"])}'))
    if picture and tag == "optional":
        about = ("Its alt text was cut off by the old site, so screen readers read a fragment of code "
                 f'(<code>{html.escape(alt.strip())}</code>).' if it["damaged"] else
                 f'Its alt text is raw LaTeX (<code>{html.escape(alt.strip())}</code>), which screen readers read out as code.')
        notes.append(("fixnote soft", f'This picture is in the course files and still displays. {about} A Canvas '
                                      f'equation is sharp at any zoom and can be edited in Canvas.'))
    if it["broken"]:
        old_html, old_label = it["tag"], "Today: broken picture"
    elif it["file"]:
        old_html = f'<img src="{html.escape(files_rel + re.sub(r"[?#].*$", "", attrs.get("src", "")[len("viewer/files/"):]))}" alt="">'
        old_label = "Today: working picture" + (" of the old equation" if r["changed"] else "")
    else:
        old_html, old_label = f'<code>{html.escape(alt)}</code>', "Today: picture (no copy in the export)"
    snippet = snippet_note = None
    if r["text"] is not None:
        new_label, new_html, latex = "After: typed as text", f'<span class="sym-new" style="font-size:1.4em">{r["text"]}</span>', None
    else:
        new_label, latex = "After: Canvas equation", r["latex"]
        new_html = B.eq_tag(latex, "mockup") if latex else "<em>The LaTeX is still needed.</em>"
        dp = B.display_paragraph(pg["html"], it["start"], it["end"]) if latex else None
        if dp:
            p_open = B.centred(pg["html"][dp[0]:dp[1]])
            snippet = p_open + B.eq_tag(latex, "fullpage") + "</p>"
            snippet_note = (f'This is the whole line, centred: in the HTML editor, replace the line that holds the old '
                            f'picture, from its <code>&lt;p</code> to its <code>&lt;/p&gt;</code> (it contains '
                            f'<code>{html.escape(it["locator"].split("/")[-1])}</code>).')
            new_label = "After: Canvas equation, centred on its own line"
            notes.append(("fixnote soft", 'This equation stands on its own line, so centre it. Method A: after '
                          '<strong>Insert Equation</strong>, keep the cursor in its line and choose <strong>Align Center</strong> '
                          '(the toolbar\'s alignment button). Method B: <strong>Copy HTML</strong> gives the whole line, centred.'))
    return dict(key=it["key"], _items=ts, num=num, tag=tag, tag_label=label, optional=optional, context=it["context"],
                cells="show", old_label=old_label, old_html=old_html, old_working=picture,
                old_meta=f'picture <code>{html.escape(it["locator"])}</code>' + (f' ({it["w"]}&times;{it["h"]} px)' if it["w"] else ""),
                new_label=new_label, new_html=new_html, verified=state(latex) if latex else None, notes=notes,
                edits=edits, latex=latex, snippet=snippet or (B.eq_tag(latex, "fullpage") if latex else None),
                snippet_note=snippet_note, hint=it["locator"].split("/")[-1],
                lint=B.lint_latex(latex) if latex else [], verdict=verdict)


def _views(pg, conv, edits, out_dir, files):
    """today / after / changes for one page, with every decided conversion and sentence edit."""
    ok = [it for it in conv if not it["res"]["skip"] and not it["res"]["problem"]]
    counts = collections.Counter(it["locator"] for it in ok)
    spec = {"equations": [dict({"img": loc}, **({"text": it["res"]["text"]} if it["res"]["text"] is not None
                                                 else {"latex": it["res"]["latex"]}), expect=counts[loc])
                          for loc, it in {it["locator"]: it for it in ok}.items()]}
    good = [ed for ed in edits if not ed.get("problem")]
    def apply(mk):
        c = B.apply_equations(pg["html"], spec, "mockup", mk, [], [])
        for ed in good:
            i = c.index(ed["find"])
            c = mk.replace(c, i, i + len(ed["find"]), ed["replace"], "diff")
        return c
    after = apply(B.Plain())
    mk = Redline()
    red = apply(mk)
    assert re.sub(B.SENTINEL, "", red) == after, f"redline drift on {pg['title']}"
    d = os.path.join(out_dir, "pages", pg["slug"])
    os.makedirs(d, exist_ok=True)
    rel = os.path.relpath(files, d).replace(os.sep, "/") + "/"
    for name, body in (("today", pg["html"]), ("after", after), ("changes", mk.render(red))):
        with open(os.path.join(d, f"{name}.html"), "w", encoding="utf-8") as f:
            f.write(_shell(name, pg, body, rel))


def _intro(course, counts, latexes, state, dec, pasted, n_bad_edits, cards, n_noverdict, n_open):
    n_ok = sum(1 for x in latexes if state(x) == "ok")
    n_un = sum(1 for x in latexes if state(x) in ("unverified", "unchecked"))
    link = lambda c: f'<a href="#{S.anchor(c["key"])}">{c["num"]}</a>'
    changed = [link(c) for c in cards if any("the equation changes" in n[1] for n in c.get("notes", []))]
    edited = [link(c) for c in cards if c.get("edits")]
    bits = [f'<li><strong>{counts["broken"]} broken</strong> card(s): pictures on the retired SAO site, which no longer load.</li>',
            f'<li><strong>{counts["fix"] + counts["sentence"]}</strong> card(s) where a picture that still displays needs a fix '
            f'(its equation changes, or a sentence beside it does).</li>' if counts["fix"] + counts["sentence"] else "",
            f'<li><strong>{counts["optional"]} optional</strong> card(s): pictures that still display; converting them replaces '
            f'raw-LaTeX alt text. Tick <em>Hide optional</em> to see only what must be fixed.</li>' if counts["optional"] else "",
            f'<li><strong>{counts["needs"]} need you</strong>: see the card, edit <code>decisions.json</code>, and run fixsheet again.</li>'
            if counts["needs"] else "",
            f'<li><strong>The equation itself changes</strong> (not only the picture) on card(s) {", ".join(changed)}.</li>' if changed else "",
            f'<li><strong>A sentence on the page changes too</strong> on card(s) {", ".join(edited)}: the card lists the words.</li>'
            if edited else "",
            f'<li>{n_ok} of {len(latexes)} distinct equations render in Canvas' + (f'; {n_un} not checked yet' if n_un else "") + '.</li>',
            (f'<li>Every card shows the verdict of two independent equation checkers' +
             (f'; {n_open} still need a decision (FIX or DECIDE).' if n_open else '.') + '</li>') if not n_noverdict else
            (f'<li>The equation checkers have not seen {n_noverdict} card(s) yet.</li>' if n_noverdict < len(cards) else
             '<li>The equation checkers have not run yet.</li>'),
            f'<li>{n_bad_edits} sentence edit(s) need attention.</li>' if n_bad_edits else "",
            f'<li>Checked after fixing: {sum(1 for v in pasted.values() if v.get("ok"))} page(s) as the sheet says, '
            f'{sum(1 for v in pasted.values() if not v.get("ok"))} with problems.</li>' if pasted else ""]
    return (f'<p class="lede">Every picture of an equation or symbol in {html.escape(course or "the course")}, with what to put in '
            f'Canvas instead. Made from the course export with the toolkit (equations.py fixsheet); nothing in the course or the '
            f'export is changed. Fix each card by hand in Canvas and tick it off: the ticks are kept in this browser only. Each page '
            f'also has three whole-page views: <strong>today</strong> (as the export has it), <strong>after</strong> (with every '
            f'card done, the optional ones included) and <strong>changes</strong> (the two compared).</p>'
            f'<div class="box"><ul>{"".join(bits)}</ul></div>')


def _footer(work, figures, dec, lost_edits=()):
    skipped = [(pg, it) for pg, conv in work for it in conv if it["res"]["skip"]]
    out = ""
    if lost_edits:
        rows = "".join(f'<li>&ldquo;{html.escape(ed.get("find") or "")}&rdquo; on &ldquo;{html.escape(str(ed.get("page")))}&rdquo;: '
                       f'{html.escape(ed["problem"])}</li>' for ed in lost_edits)
        out += f'<div class="note"><strong>Sentence edits that could not be placed</strong> (fix them in decisions.json):<ul>{rows}</ul></div>'
    if skipped:
        rows = "".join(f'<li>{html.escape(pg["title"])}: <code>{html.escape(it["locator"])}</code>'
                       + (f' ({html.escape(dec["pictures"][it["locator"]].get("why", ""))})' if dec["pictures"][it["locator"]].get("why") else "")
                       + "</li>" for pg, it in skipped)
        out += f'<div class="note"><strong>Left as they are</strong> (<code>"skip": true</code> in decisions.json):<ul>{rows}</ul></div>'
    if figures:
        rows = "".join(f'<li>{html.escape(pg["title"])}: <em>{html.escape(B.img_attrs(it["tag"]).get("alt", "") or it["locator"])}</em></li>'
                       for pg, it in figures)
        out += (f'<div class="note"><strong>Probably not equations:</strong> {len(figures)} picture(s) are short and wide like an '
                f'equation but are not marked as one. They look like figures and are left alone; glance at them to be '
                f'sure:<ul>{rows}</ul></div>')
    return out


def fixsheet(export_js, out_dir, verify=True, fetch=None, out=print, host=None):
    """The fix sheet, for the Canvas at `host` (a --host value), which the sheet then keeps; without it, for the
    sheet's own (sheet_host). Returns the exit code."""
    try:
        return _fixsheet(export_js, out_dir, verify, fetch, out, host)
    except DecisionsError as e:
        out(str(e)); return 2


def _fixsheet(export_js, out_dir, verify, fetch, out, host):
    if host is not None and not host_of(host):
        return _bad_host(host, out)
    use, source = (host_of(host), "--host") if host is not None else sheet_host(os.path.abspath(out_dir))
    if not use:
        out(source); return 2
    out(f"Canvas: {use} ({source})")
    return build(export_js, out_dir, verify, fetch, out, host_of(host) if host is not None else None)


# --- the after-paste check -----------------------------------------------------------------------
def check_pasted(out_dir, target=None, fetch=None, out=print, host=None):
    """Check pages copied out of Canvas against the sheet, for the sheet's Canvas (sheet_host), or for `host`
    (a --host value) in this check only. Returns the exit code."""
    try:
        return _check(out_dir, target, fetch, out, host)
    except DecisionsError as e:
        out(str(e)); return 2


def _check(out_dir, target, fetch, out, host):
    if host is not None and not host_of(host):
        return _bad_host(host, out)
    own, problem = sheet_host(os.path.abspath(out_dir))
    if not own:
        out(problem); return 2
    with canvas_host(host_of(host) if host is not None else own):
        rc, done = _check_pasted(os.path.abspath(out_dir), target, out)
    if done:                                                     # the sheet stays for its own Canvas
        build(load_decisions(os.path.abspath(out_dir))["export"], out_dir, verify=False, fetch=fetch,
              out=lambda *a: None)
        out(done)
    return rc


def _check_pasted(out_dir, target, out):
    """(exit code, the closing line once the pages are checked and pasted-check.json written, else None)."""
    dec = load_decisions(out_dir)
    if not dec.get("export") or not os.path.exists(dec["export"]):
        out(f"Run fixsheet first: {out_dir}/{DECISIONS} does not name the course export."); return 2, None
    target = target or os.path.join(out_dir, "pasted")
    paths = ([os.path.join(target, f) for f in sorted(os.listdir(target)) if f.endswith(".html")]
             if os.path.isdir(target) else [target] if os.path.exists(target) else [])
    if not paths:
        out(f"No pasted pages found at {target}: copy a fixed page's HTML out of Canvas into pasted/<slug>.html.")
        return 2, None
    course, pages = load_export(dec["export"])
    by_slug = {pg["slug"]: pg for pg in pages}
    files = os.path.join(os.path.dirname(dec["export"]), "files")
    edits = sentence_edits(dec, pages)
    try:
        results = B.load_json(os.path.join(out_dir, PASTED))
    except (OSError, ValueError):
        results = {}
    today, bad = datetime.date.today().isoformat(), 0
    for path in paths:
        slug = os.path.basename(path)[:-5]
        pg = by_slug.get(slug)
        if not pg:
            out(f"  ?  {slug}: no page with that name on the sheet (name the file after the page, as the sheet says)"); bad += 1
            continue
        got_html = B.read_text(path)
        problems, notes = [], []
        items = [it for it in E.scan(pg["html"], files=files) if it["kind"] in E.CONVERTIBLE]
        for it, m in zip(items, [m for m in B.IMG_TAG.finditer(pg["html"])
                                 if any(m.group(0) == x["tag"] for x in items)]):
            it["start"], it["end"] = m.start(), m.end()
        res = {it["locator"]: resolve(it, dec["pictures"].get(it["locator"], {})) for it in items}
        imgs = list(map(B.img_attrs, B.IMG_TAG.findall(got_html)))
        left = collections.Counter(B.img_locator(a) for a in imgs if B.is_bitmap_equation(a) or B.is_latex_picture(a))
        expected = collections.Counter()
        for it in items:
            r = res[it["locator"]]
            if r["skip"]:
                continue
            optional = not it["broken"] and not r["changed"]      # a sentence beside it is checked separately
            if left[it["locator"]]:
                left[it["locator"]] -= 1
                (notes if optional else problems).append(
                    f"the picture {it['locator']} is still on the page" + (" (optional)" if optional else ""))
                continue
            if r["latex"]:
                expected[_norm(r["latex"])] += 1
        elsewhere = collections.Counter()                       # equations whose address names another Canvas
        for a in imgs:
            if not B.is_equation_image(a):
                continue
            m = re.match(r"https?://([^/]+)(?=/)", a.get("src", ""))
            if m and m.group(1).lower() != B.CANVAS_HOST.lower():
                elsewhere[m.group(1).lower()] += 1
                a = dict(a, src=a["src"][m.end():])             # the rest of the tag is still checked
            problem = B.check_equation_tag(a)
            if problem:
                problems.append(f"an equation tag is inconsistent: {problem}")
        for h, n in elsewhere.items():
            problems.append(f"{n} equation(s) point at {h}, not {B.CANVAS_HOST}: if {h} is your Canvas, run "
                            f"fixsheet again with --host {h} (the sheet then keeps it), then check-pasted")
        for m in B.IMG_TAG.finditer(got_html):
            a = B.img_attrs(m.group(0))
            dp = B.is_equation_image(a) and B.display_paragraph(got_html, m.start(), m.end())
            if dp and B.centred(got_html[dp[0]:dp[1]]) != got_html[dp[0]:dp[1]]:
                notes.append(f"an equation on its own line is not centred: {a.get('data-equation-content', '')[:50]}")
        got = collections.Counter(_norm(x) for x in B.page_equations(got_html))
        for x, n in (expected - got).items():
            problems.append(f"missing equation ({n}x): {x}")
        for x, n in (got - expected).items():
            notes.append(f"an equation not on the sheet ({n}x): {x}")
        text = _text(got_html)
        page_edits = [ed for ed in edits.get(slug, []) if not ed["problem"]]
        for ed in page_edits:
            if _norm(ed["replace"]) not in text or (_norm(ed["find"]) not in _norm(ed["replace"]) and _norm(ed["find"]) in text):
                problems.append(f"the sentence edit is not made: \"{ed['find']}\" -> \"{ed['replace']}\"")
        # every typed symbol: its paragraph, with the characters typed (and any sentence edit made), is on the page
        for it in items:
            it["res"] = res[it["locator"]]
        for block, ts in _symbol_paragraphs(pg, items).items():
            want = _text(_typed(pg, block, ts))
            for ed in page_edits:
                want = want.replace(_norm(ed["find"]), _norm(ed["replace"]))
            if want in text:
                continue
            missing = [f"{ch} (after \"{before.strip()}\")" for ch, before, pat in symbol_windows(pg, block, ts)
                       if not re.search(pat, text)]
            if missing:
                problems.append(f"typed symbol(s) not found: {'; '.join(missing)}")
            else:
                notes.append(f"the paragraph beginning \"{want[:50]}\" differs from the sheet in other words "
                             f"(its typed symbols are there): check it by eye")
        results[slug] = {"ok": not problems, "problems": problems, "notes": notes, "checked": today}
        bad += bool(problems)
        out(f"  {'ok' if not problems else 'PROBLEM'}  {pg['title']}" + "".join(f"\n      - {p}" for p in problems)
            + "".join(f"\n      (note) {n}" for n in notes))
    _save_json(os.path.join(out_dir, PASTED), results)
    return (1 if bad else 0), f"\n{len(paths)} pasted page(s) checked, {bad} with problems. The sheet now shows the result."


if __name__ == "__main__":
    sys.exit(E.main())
