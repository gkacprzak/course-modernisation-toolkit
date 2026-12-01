"""One HTML page listing every equation of a module or a course: the old picture beside what Canvas
draws, the words around it, the LaTeX, the notes, the automatic checks and the review. Shared by
equations.py `review` (the module sheet, mode "review") and `fixsheet` (the quick-fix sheet for fixing a
course by hand in Canvas, mode "fix": copy buttons, tick-boxes and a "hide optional" switch).

The page carries its own CSS and JavaScript. Equations render from https://<CANVAS_HOST>/equation_images/...,
so it needs a network connection to show them, and old pictures load from the course export by a path
relative to the sheet, so keep the sheet and the export where they were when it was made.

A page is {"title", "module", "key", "sub" (HTML), "banner" (HTML), "cards": [card]}. A card is a dict:
  key        stable id, "<page-slug>/<locator>" (#n for a repeat); anchors, ticks and verdicts use it
  num        its number on the sheet (the worksheet's numbering, in review mode)
  tag        "broken" | "fix" | "sentence" | "optional" | "needs" | "new" | "converted"
  tag_label  the words on the tag
  optional   True for a card the owner may skip (fix mode: "hide optional" hides it)
  where      e.g. "Equation 2 of 4 on this page"
  what       HTML above the cells (instructions for a symbol paragraph)
  context    (words before, words after), or None
  cells      "show" (one picture each side) or "para" (a paragraph each side)
  old_label, old_html, old_meta, old_working   the left cell (old_working: the picture still displays)
  new_label, new_html                          the right cell
  verified   "ok" | "failed" | "unverified" | "unchecked" | None (no LaTeX)
  notes      [(css class, HTML)]: corrected / repaired / transcribed / needs-you / optional notes
  edits      [{"label", "find", "replace", "problem"}]: sentence edits to make by hand
  latex, snippet   the LaTeX and the exact Canvas HTML (None for symbols)
  copy_line  for a symbol paragraph that is one short line: the whole corrected line
  hint       what the old tag contains, to find it in Canvas's HTML editor
  lint       the automatic checks' warnings
  reviewed   None, or {"by", "date", "note"} (review mode)
  verdict    None, or {"verdict": "OK|FIXED|DECIDE|NOTE", "note"} (the equation checkers)
"""
import html, re

E = html.escape

CSS = """
:root { --ink:#1a1a1a; --muted:#5b6470; --line:#e3e6ea; --bg:#f4f5f7; --card:#fff; --red:#b3261e; --redbg:#fdecea;
        --blue:#1560d4; --bluebg:#eef4ff; --gold:#fbf7ec; --goldline:#e6a817; --green:#1e6b34; --greenbg:#e6f4ea; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; }
.wrap { max-width:980px; margin:0 auto; padding:24px 16px 80px; }
h1 { font-size:1.7em; margin:0 0 4px; color:#0b3d5c; } h2 { font-size:1.3em; margin:0; color:#0b3d5c; }
.lede { color:var(--muted); margin:0 0 18px; }
.box { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 18px; margin-bottom:16px; }
.box ul, .box ol { margin:6px 0 0; padding-left:22px; } .box li { margin:3px 0; }
.how { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:16px; } .how h3 { margin:0 0 4px; font-size:1.02em; color:#134c73; }
.toc { columns:2; column-gap:28px; margin:6px 0 0; padding-left:20px; }
.progress { position:sticky; top:0; z-index:5; background:#0b3d5c; color:#fff; padding:8px 16px; font-size:.92em;
  display:flex; flex-wrap:wrap; gap:6px 16px; align-items:center; }
.progress label { margin-left:auto; cursor:pointer; }
.page { margin:28px 0; } .sub { color:var(--muted); margin:2px 0 10px; font-size:.92em; }
.banner { border-radius:8px; padding:8px 12px; margin:6px 0 10px; font-size:.9em; }
.banner.good { background:var(--greenbg); color:var(--green); } .banner.bad { background:var(--redbg); color:var(--red); }
.card { background:var(--card); border:1px solid var(--line); border-left:4px solid var(--red); border-radius:10px; padding:12px 16px; margin:10px 0; }
.card.optional { border-left-color:#a7b0ba; } .card.t-converted, .card.t-new { border-left-color:var(--blue); }
.card.t-needs { border-left-color:var(--goldline); }
.card.is-done { border-color:#8cc59c; border-left-color:var(--green); background:#f6fbf7; }
body.no-optional .card.optional, body.no-optional .only-optional { display:none; }
.head { display:flex; align-items:center; gap:8px; margin-bottom:6px; flex-wrap:wrap; }
.num { display:inline-block; min-width:24px; text-align:center; background:#0b3d5c; color:#fff; border-radius:12px; font-size:.8em; font-weight:700; }
.tag { font-size:.72em; font-weight:700; letter-spacing:.05em; text-transform:uppercase; padding:1px 8px; border-radius:10px; background:var(--redbg); color:var(--red); }
.tag.optional { background:#eceff1; color:var(--muted); } .tag.converted, .tag.new { background:var(--bluebg); color:var(--blue); }
.tag.needs, .tag.edits { background:var(--gold); color:#7a5a00; }
.where { font-size:.85em; color:var(--muted); }
.tick { margin-left:auto; font-size:.88em; font-weight:600; color:var(--green); cursor:pointer; white-space:nowrap; }
.what { font-size:.95em; margin-bottom:8px; }
.chip { display:inline-block; min-width:22px; text-align:center; background:#dbe7ff; border:1px solid #9db8ef; border-radius:4px; padding:0 5px; font-weight:700; }
.ctx { color:var(--muted); font-size:.92em; margin-bottom:8px; }
.ctx mark { background:var(--gold); color:#7a5a00; padding:0 3px; border-radius:3px; }
.cols { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.col { border:1px solid var(--line); border-radius:8px; padding:8px 10px; min-width:0; }
.lbl { font-size:.72em; font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); }
.show { min-height:56px; display:flex; align-items:center; justify-content:center; padding:10px 4px; overflow-x:auto; border-radius:6px; }
.show.old { background:var(--redbg); color:var(--red); font-size:.85em; } .show.old.working { background:#f3f4f6; color:var(--ink); }
.show.new { background:var(--bluebg); } .show img { max-width:100%; }
.para { font-size:.92em; border-radius:6px; padding:4px 10px; overflow-wrap:anywhere; } .para p { margin:4px 0; }
.para.old { background:var(--redbg); } .para.new { background:var(--bluebg); }
.para.old img.teximage { outline:1px dashed var(--red); min-width:14px; min-height:16px; vertical-align:middle; }
.sym-new { background:#dbe7ff; outline:2px solid var(--blue); border-radius:2px; padding:0 2px; font-weight:700; }
.meta { font-size:.82em; color:var(--muted); margin:4px 0 0; }
.badge { display:inline-block; padding:1px 8px; border-radius:10px; font-size:.9em; font-weight:600; }
.badge.green { background:var(--greenbg); color:var(--green); } .badge.red { background:var(--redbg); color:var(--red); }
.badge.grey { background:#eceff1; color:var(--muted); }
.latex { margin-top:10px; }
.copyrow { display:flex; gap:8px; align-items:flex-start; margin-top:4px; }
.copyrow code, .copyrow pre, pre { flex:1; min-width:0; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.86em;
  background:#f6f7f9; border:1px solid var(--line); border-radius:6px; padding:6px 8px; margin:0; white-space:pre-wrap; word-break:break-all; }
button { font:inherit; font-size:.85em; font-weight:600; color:#fff; background:var(--blue); border:0; border-radius:6px; padding:6px 12px; cursor:pointer; white-space:nowrap; }
button:hover { background:#0f4fb0; }
details summary { cursor:pointer; color:var(--blue); font-size:.88em; margin-top:8px; }
.fixnote { background:var(--gold); border-left:4px solid var(--goldline); border-radius:6px; padding:8px 12px; margin-top:10px; font-size:.9em; }
.fixnote.soft { background:#f6f7f9; border-left-color:#a7b0ba; } .fixnote.bad { background:var(--redbg); border-left-color:var(--red); }
.fixnote ol { margin:4px 0 0; padding-left:20px; }
.checks { margin-top:10px; font-size:.88em; border-top:1px dashed var(--line); padding-top:8px; }
.checks ul { margin:4px 0 0; padding-left:20px; } .checks .row { margin-top:4px; }
.verdict { display:inline-block; padding:1px 8px; border-radius:10px; font-weight:700; font-size:.92em; }
.verdict.v-ok { background:var(--greenbg); color:var(--green); } .verdict.v-fix { background:var(--redbg); color:var(--red); }
.verdict.v-note { background:var(--gold); color:#7a5a00; } .verdict.v-none { background:#eceff1; color:var(--muted); }
.note { background:var(--card); border:1px dashed #b8bec6; border-radius:10px; padding:12px 16px; margin:18px 0; font-size:.92em; }
a { color:var(--blue); }
@media (max-width:760px) { .cols, .how { grid-template-columns:1fr; } .toc { columns:1; } .copyrow { flex-direction:column; } }
"""

SCRIPT = """
(function () {
  var KEY = document.body.getAttribute('data-store') || 'equation-sheet';
  var state = {};
  try { state = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { state = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
  var boxes = document.querySelectorAll('input[data-card]');
  function refresh() {
    var n = {must: 0, opt: 0};
    boxes.forEach(function (b) {
      var card = document.getElementById(b.getAttribute('data-anchor'));
      if (card) card.classList.toggle('is-done', b.checked);
      if (b.checked) n[card && card.classList.contains('optional') ? 'opt' : 'must']++;
    });
    document.querySelectorAll('.count-must').forEach(function (el) { el.textContent = n.must; });
    document.querySelectorAll('.count-opt').forEach(function (el) { el.textContent = n.opt; });
  }
  boxes.forEach(function (b) {
    b.checked = !!state[b.getAttribute('data-card')];
    b.addEventListener('change', function () { state[b.getAttribute('data-card')] = b.checked; save(); refresh(); });
  });
  refresh();
  var hide = document.getElementById('hide-optional');
  if (hide) {
    var apply = function () { document.body.classList.toggle('no-optional', hide.checked); };
    try { hide.checked = localStorage.getItem(KEY + '-hide') === '1'; } catch (e) {}
    hide.addEventListener('change', function () { try { localStorage.setItem(KEY + '-hide', hide.checked ? '1' : '0'); } catch (e) {} apply(); });
    apply();
  }
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta); return ok;
  }
  document.querySelectorAll('button[data-copy]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = document.getElementById(btn.getAttribute('data-copy')).textContent;
      var label = btn.textContent;
      function done(ok) { btn.textContent = ok ? 'Copied' : 'Select and copy it by hand'; setTimeout(function () { btn.textContent = label; }, 1500); }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopy(text)); });
      } else { done(fallbackCopy(text)); }
    });
  });
})();
"""

HOW_TO_FIX = """<div class="box how">
<div><h3>Symbols: type them</h3><ol>
<li>In Canvas, open the page and click <strong>Edit</strong>.</li>
<li>Click the broken picture, press <strong>Delete</strong>, and type the character the card shows (in order, if a paragraph has several).</li>
<li>Some are only 1 to 3 px wide: put the cursor just after one and press <strong>Backspace</strong>, or use the HTML editor
and replace each <code>&lt;img ...&gt;</code> tag the card names with its character.</li>
<li><strong>Save</strong>, and compare with the card's &ldquo;After&rdquo;.</li></ol></div>
<div><h3>Equations, method A: the equation editor</h3><ol>
<li>Click the picture and press <strong>Delete</strong>.</li>
<li>Open <strong>Insert Math Equation</strong> (&radic;x on the toolbar, or <strong>Insert &rarr; Equation</strong>).</li>
<li>Turn on <strong>Directly Edit LaTeX</strong>, paste (<strong>Copy LaTeX</strong>) and click <strong>Insert Equation</strong>.</li>
<li>If the card says the equation stands on its own line, centre that line (<strong>Align Center</strong>). Then <strong>Save</strong>.</li></ol></div>
<div><h3>Equations, method B: the HTML editor</h3><ol>
<li>Click <strong>&lt;/&gt;</strong> at the bottom right of the editor.</li>
<li>Search (&#8984;F / Ctrl+F) for the picture's code on the card and select its whole <code>&lt;img ... &gt;</code> tag.</li>
<li>Paste over it (<strong>Copy HTML</strong>; for an equation on its own line it is the whole line, centred, so
replace that line), then <strong>Save</strong>.</li></ol></div>
<div><h3>Optional: check a page after fixing it</h3><ol>
<li>In Canvas, open the fixed page, click <strong>Edit</strong>, then <strong>&lt;/&gt;</strong>; select all and copy.</li>
<li>Paste it into a plain-text file (TextEdit: Format &rarr; Make Plain Text; or Notepad) and save it in a folder
called <code>pasted</code> beside this sheet, named as the page heading below says (&ldquo;file for the check after
fixing&rdquo;).</li>
<li>Ask whoever made this sheet to run <code>equations.py check-pasted</code>: each page then shows whether it
matches the sheet.</li></ol></div>
</div>"""


def anchor(key):
    """An HTML id for a card key."""
    return "eq-" + re.sub(r"[^A-Za-z0-9_-]+", "-", key).strip("-")


def badge(verified):
    return {
        "ok": '<span class="badge green">renders in Canvas</span>',
        "failed": '<span class="badge red">Canvas could not render it</span>',
        "unverified": '<span class="badge grey">not yet verified</span>',
        "unchecked": '<span class="badge grey">not checked (offline, or Canvas could not be reached)</span>',
    }.get(verified, "")


def _verdict(v):
    if not v:
        return ('<div class="row"><strong>Equation checkers (two agents):</strong> '
                '<span class="verdict v-none">not yet checked</span></div>')
    word = (v.get("verdict") or "?").upper()
    cls = "v-" + {"OK": "ok", "FIXED": "ok", "FIX": "fix", "NOTE": "note", "DECIDE": "note"}.get(word, "none")
    return (f'<div class="row"><strong>Equation checkers (two agents):</strong> <span class="verdict {cls}">{E(word)}</span> '
            f'{E(v.get("note", ""))}</div>')


def _edits(card, mode):
    if not card.get("edits"):
        return ""
    items = []
    for j, ed in enumerate(card["edits"]):
        cid = f'{anchor(card["key"])}-edit{j}'
        problem = (f'<div class="fixnote bad">{E(ed["problem"])}</div>' if ed.get("problem") else "")
        copy = (f'<div class="copyrow"><code id="{cid}">{E(ed["replace"])}</code>'
                f'<button type="button" data-copy="{cid}">Copy new wording</button></div>' if mode == "fix" else "")
        items.append(f'<li>{E(ed.get("label") or "A sentence on this page")}: change &ldquo;{E(ed["find"])}&rdquo; to '
                     f'&ldquo;<strong>{E(ed["replace"])}</strong>&rdquo;{copy}{problem}</li>')
    return ('<div class="fixnote"><strong>Also edit the text on this page</strong> (words, not the equation; only the '
            f'quoted words change, so any links around them stay):<ol>{"".join(items)}</ol></div>')


def _card(card, mode):
    key, a = card["key"], anchor(card["key"])
    tick = (f'<label class="tick"><input type="checkbox" data-card="{E(key)}" data-anchor="{a}"> Done in Canvas</label>'
            if mode == "fix" else "")
    where = f'<span class="where">{E(card["where"])}</span>' if card.get("where") else ""
    n_ed = len(card.get("edits") or [])
    extra = f'<span class="tag edits">+ {n_ed} text edit{"s" if n_ed != 1 else ""}</span>' if n_ed else ""
    head = (f'<div class="head"><span class="num">{card["num"]}</span><span class="tag {E(card["tag"])}">'
            f'{E(card["tag_label"])}</span>{extra}{where}{tick}</div>')
    ctx = ""
    if card.get("context"):
        before, after = card["context"]
        ctx = f'<div class="ctx">&hellip;{E(before)} <mark>[here]</mark> {E(after)}&hellip;</div>'
    cell = card.get("cells", "show")
    old_cls = f'{cell} old' + (" working" if card.get("old_working") else "")
    cols = "" if cell == "none" else (f'<div class="cols"><div class="col"><div class="lbl">{E(card["old_label"])}</div>'
            f'<div class="{old_cls}">{card["old_html"]}</div><div class="meta">{card.get("old_meta", "")}</div></div>'
            f'<div class="col"><div class="lbl">{E(card["new_label"])}</div><div class="{cell} new">{card["new_html"]}</div>'
            f'<div class="meta">{badge(card.get("verified"))}</div></div></div>')
    notes = "".join(f'<div class="{E(cls)}">{body}</div>' for cls, body in card.get("notes", []))
    rows = []
    if card.get("latex") is not None:
        lint = card.get("lint") or []
        rows.append("<div><strong>Automatic checks:</strong> " + ("none raised" if not lint else
                    "<ul>" + "".join(f"<li>{E(w)}</li>" for w in lint) + "</ul>") + "</div>")
    if mode == "review" and card.get("latex") is not None:
        r = card.get("reviewed")
        rows.append('<div class="row"><strong>Recorded review:</strong> ' + (
            f'reviewed by {E(r.get("by", "?"))} on {E(r.get("date", "?"))}' + (f': {E(r["note"])}' if r.get("note") else "")
            if r else '<span class="verdict v-none">not yet recorded</span> (equations.py approve)') + "</div>")
    if (mode == "fix" and not card.get("no_checkers")) or card.get("verdict"):
        rows.append(_verdict(card.get("verdict")))
    checks = f'<div class="checks">{"".join(rows)}</div>' if rows else ""
    tex = ""
    if card.get("latex") is not None:
        if mode == "fix":
            tex = (f'<div class="latex"><span class="lbl">LaTeX for the equation editor</span><div class="copyrow">'
                   f'<code id="{a}-tex">{E(card["latex"])}</code><button type="button" data-copy="{a}-tex">Copy LaTeX</button></div></div>'
                   f'<details><summary>HTML, for the HTML editor (method B)</summary><div class="copyrow">'
                   f'<pre id="{a}-html">{E(card["snippet"])}</pre><button type="button" data-copy="{a}-html">Copy HTML</button></div>'
                   + (f'<p class="meta">{card["snippet_note"]}</p>' if card.get("snippet_note") else
                      f'<p class="meta">Replace the whole old <code>&lt;img ...&gt;</code> tag; it contains '
                      f'<code>{E(card["hint"])}</code>.</p>' if card.get("hint") else "") + "</details>")
        else:
            tex = (f'<div class="latex"><span class="lbl">LaTeX</span><div class="copyrow"><code>{E(card["latex"])}</code></div></div>'
                   f'<details><summary>The HTML that goes into Canvas</summary><pre>{E(card["snippet"])}</pre></details>')
    elif card.get("copy_line") and mode == "fix":
        tex = (f'<div class="latex"><span class="lbl">Or replace the whole line with</span><div class="copyrow">'
               f'<code id="{a}-line">{E(card["copy_line"])}</code><button type="button" data-copy="{a}-line">Copy line</button></div></div>')
    cls = "card" + (" optional" if card.get("optional") else "") + f' t-{card["tag"]}'
    return (f'\n<div class="{cls}" id="{a}">{head}{card.get("what", "")}{ctx}{cols}{notes}{_edits(card, mode)}'
            f'{checks}{tex}</div>')


def render(title, intro_html, pages, mode, store_key="equation-sheet", footer_html=""):
    """The whole sheet. mode: "review" (module sheet) or "fix" (quick-fix sheet)."""
    assert mode in ("review", "fix")
    cards = [c for p in pages for c in p["cards"]]
    keys = [c["key"] for c in cards]
    assert len(keys) == len(set(keys)), "card keys must be unique"
    n_must = sum(1 for c in cards if not c.get("optional"))
    n_opt = len(cards) - n_must

    def toc_row(p):
        must = sum(1 for c in p["cards"] if not c.get("optional")); opt = len(p["cards"]) - must
        n_ed = sum(len(c.get("edits") or []) for c in p["cards"])
        what = ", ".join(x for x in (f"{must} to fix" if must and mode == "fix" else f"{must}" if must else "",
                                     f"{opt} optional" if opt else "",
                                     f"{n_ed} text edit{'s' if n_ed != 1 else ''}" if n_ed else "") if x)
        cls = ' class="only-optional"' if mode == "fix" and not must else ""
        return f'<li{cls}><a href="#{anchor(p["key"])}">{E(p["title"])}</a> ({what})</li>'
    toc = "".join(toc_row(p) for p in pages if p["cards"])
    sections = []
    for p in pages:
        if not p["cards"]:
            continue
        must = sum(1 for c in p["cards"] if not c.get("optional"))
        cls = ' only-optional' if mode == "fix" and not must else ""
        sections.append(f'\n<section class="page{cls}" id="{anchor(p["key"])}"><h2>{E(p["title"])}</h2>'
                        f'<p class="sub">{p.get("sub", "")}</p>{p.get("banner", "")}{"".join(_card(c, mode) for c in p["cards"])}'
                        f'</section>')
    if mode == "fix":
        bar = (f'<div class="progress"><strong>{E(title)}</strong> <span>To fix: <span class="count-must">0</span> of {n_must} '
               f'cards done</span>' + (f' <span>Optional: <span class="count-opt">0</span> of {n_opt} cards done</span>'
                                       if n_opt else "")
               + ('<label><input type="checkbox" id="hide-optional"> Hide optional</label>' if n_opt else "") + "</div>")
        how = HOW_TO_FIX
    else:
        bar, how = f'<div class="progress"><strong>{E(title)}</strong> <span>{len(cards)} item(s)</span></div>', ""
    return f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title><style>{CSS}</style></head><body data-store="{E(store_key)}">
{bar}
<div class="wrap">
<h1>{E(title)}</h1>
{intro_html}
<div class="box"><p style="margin:0 0 4px">Pages:</p><ol class="toc">{toc}</ol></div>
{how}
{''.join(sections)}
{footer_html}
</div><script>{SCRIPT}</script></body></html>"""
