#!/usr/bin/env python3
"""Fail-loud mechanical gate for finished pages — run this BEFORE pasting into Canvas.

Turns the checks we used to do by ad-hoc grep into one command that refuses to ship.
It reads the paste-ready `*--FULL-PAGE.html` deliverables and reports FAILs (ship-blockers,
non-zero exit) and WARNs (look, but not blocking).

Usage:
  python3 scripts/gate.py                 # every Module-*/full-page/*.html under BASE
  python3 scripts/gate.py 5               # just module 5 (a MODULES key)
  python3 scripts/gate.py path/to/dir     # every *--FULL-PAGE.html under a folder
  python3 scripts/gate.py path/to/one.html
  python3 scripts/gate.py --cid 12345     # pin the expected Canvas course id (else inferred)
  python3 scripts/gate.py 5 --allow-unverified-equations   # offline only: unverified equations warn
  python3 scripts/gate.py 5 --allow-unreviewed-equations   # drafts only: unreviewed equations warn

Checks (see the taxonomy in README): dashes, course-ids, tag balance, duplicate ids,
footnote marker<->list bijection, upload placeholders, equations (Canvas equation images must be
consistent, verified and reviewed, and the automatic LaTeX checks are listed as warnings; pictures of
equations fail), alt-text quality census,
mixed-content image srcs, dead-tech / slide relics, leftover export refs, duplicated passages.

Config knobs are at the top. Exit code 0 = clean (WARNs allowed), 1 = at least one FAIL.
"""
import sys, os, re, glob, html, collections

sys.path.insert(0, os.path.dirname(__file__))
import build_lib as B
import equations as E

# --- policy knobs -------------------------------------------------------------
ALLOW_DIGIT_EN_DASH = False   # toolkit default: ZERO dashes (strip_dashes turns ranges into " to ").
                              # set True only if your course opted into "digit–digit" ranges.
TARGET_CID = None             # None = infer the dominant course id and flag any outlier.
ALLOW_UNVERIFIED_EQ = False   # True only for offline work: unverified equations warn instead of failing.
ALLOW_UNREVIEWED_EQ = False   # True only for drafts: equations nobody has reviewed warn instead of failing.

# --- relic / cruft signatures (dead-tech + slide-era leftovers) ---------------
RELIC_FAIL = [
    (r'\[\[eq:', 'unexpanded [[eq: ...]] placeholder'),
    (r'(?i)get\s+(?:the\s+)?(?:adobe\s+)?flash', 'Flash plugin link/text'),
    (r'(?i)quicktime', 'QuickTime reference'),
    (r'(?i)requires?\s+flash', 'Flash requirement'),
    (r'#ffcc99', 'orange slide-highlight span colour'),
    (r'(?i)javascript:', 'javascript: link'),
    (r'\.(?:swf|fla)\b', 'Flash asset reference'),
]
RELIC_WARN = [
    (r'\[MP4[^\]]*\]|\[MOV[^\]]*\]|\[AVI[^\]]*\]', 'slide-era [MP4/MOV/AVI, size] annotation'),
    (r'(?i)on the next (?:slide|page)', '"on the next slide/page" prompt'),
    (r'(?i)in the next (?:slide)', '"in the next slide" prompt'),
    (r'(?i)have a think before', '"have a think before…" slide prompt'),
    (r'<figcaption[^>]*>\s*<sup>\s*Hero:', '"Hero:" prefix left on a caption'),
    (r'\bTODO\b|\bREPLACE_ME\b|\bFIXME\b|\bXXX\b', 'editorial placeholder leak'),
]

# container tags whose imbalance is a real markup bug (void/optional-close tags excluded)
BALANCE_FAIL = ['figure', 'figcaption', 'details', 'summary', 'ol', 'ul', 'table', 'div']
BALANCE_WARN = ['p', 'li', 'strong', 'em', 'sup', 'h2', 'h3', 'h4']


def visible(c):
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', c))).strip()


def module_key(path):
    """(paths, key) when `path` is a module's full page (so its refs file can be found), else None."""
    d = os.path.realpath(os.path.dirname(path))
    for mod in B.MODULES:
        P = B.paths(mod)
        if os.path.realpath(P['full']) == d and path.endswith('--FULL-PAGE.html'):
            return P, os.path.basename(path)[:-len('--FULL-PAGE.html')]
    return None


def refs_pending(path, c):
    """How many references the page's refs file says to attach when the page has none attached (a page
    built but never run through attach_refs.py would otherwise pass every other check). 0 = fine."""
    mk = module_key(path)
    if not mk or 'data-added-refs="1"' in c:
        return 0
    P, key = mk
    rp = f"{P['refs']}/{key}.json"
    if not os.path.exists(rp):
        return 0
    refs, _ = B.included_refs(B.load_json(rp).get("refs", []))
    return len(refs)


def check_page(path):
    """Return (name, fails, warns) for one full-page file."""
    c = B.read_text(path)
    name = os.path.basename(path)
    fails, warns = [], []

    # 0. references attached at all? -------------------------------------------
    pending = refs_pending(path, c)
    if pending:
        fails.append(f"refs file lists {pending} reference(s) but none are attached (run attach_refs.py)")

    # 1. dashes (in every spelling: characters, named and numeric entities) ----
    cd = B.canon_dashes(c)
    em = cd.count('—')
    if ALLOW_DIGIT_EN_DASH:
        # allow numeric RANGES only; flag any other en dash. Strip tags first so a superscript or
        # unit-bearing range (10<sup>3</sup>–10<sup>4</sup>, "0.8 AU–1.1 AU") reads as a range.
        text = re.sub(r'<[^>]+>', '', cd)
        en_total = text.count('–')
        range_en = len(re.findall(r'\d[\d.,]*\s*[A-Za-z%°]{0,6}\s*–\s*(?=\d)', text))
        bad_en = en_total - range_en
        if em: fails.append(f"{em} em dash(es)")
        if bad_en > 0: fails.append(f"{bad_en} non-range en dash(es) (of {en_total})")
    else:
        en = cd.count('–')
        if em: fails.append(f"{em} em dash(es)")
        if en: fails.append(f"{en} en dash(es)")

    # 2. course-ids handled at course level (needs all pages) -------------------

    # 3. tag balance ------------------------------------------------------------
    for tag in BALANCE_FAIL + BALANCE_WARN:
        opens = len(re.findall(r'<' + tag + r'(?=[\s>])', c))
        closes = len(re.findall(r'</' + tag + r'>', c))
        if opens != closes:
            msg = f"<{tag}> imbalance {opens} open / {closes} close"
            (fails if tag in BALANCE_FAIL else warns).append(msg)

    # 4. duplicate ids ----------------------------------------------------------
    ids = re.findall(r'\sid="([^"]+)"', c)
    dup = [i for i, n in collections.Counter(ids).items() if n > 1]
    if dup:
        fails.append(f"duplicate id(s): {', '.join(dup[:8])}")

    # 5. footnote marker <-> References bijection -------------------------------
    # marker contiguity is the primary signal for a dropped/duplicated marker; the list
    # count is a secondary cross-check. Detect the References <ol> robustly: prefer the
    # toolkit's data-added-refs marker, else the first <ol> after a References heading
    # (older attach_refs versions add no marker attribute).
    marker_nums = [int(m) for m in re.findall(r'<sup class="footnote">\[<a[^>]*>(\d+)</a>\]</sup>', c)]
    ol = re.search(r'<ol data-added-refs="1"[^>]*>(.*?)</ol>', c, re.S)
    if not ol:
        head = re.search(r'<h[23][^>]*>\s*References\s*</h[23]>', c)
        if head:
            ol = re.search(r'<ol\b[^>]*>(.*?)</ol>', c[head.end():], re.S)
    if marker_nums or ol:
        n_refs = len(re.findall(r'<li\b', ol.group(1))) if ol else 0
        # honour <ol start="N"> (bespoke pages may continue numbering, e.g. start at 4)
        start = 1
        if ol:
            sm = re.search(r'\bstart="(\d+)"', ol.group(0))
            if sm: start = int(sm.group(1))
        mset = set(marker_nums)
        # (a number repeated across the page is legitimate: one source cited at several points
        # reuses its number, by design — so repeats are NOT a defect.)
        if ol and mset:
            expected = set(range(start, start + n_refs))
            missing = sorted(expected - mset)   # a list entry with no in-text marker (dropped marker)
            extra = sorted(mset - expected)     # a marker with no matching list entry
            # A split-page set (a long page cut into "Part N of M" children) legitimately keeps its
            # markers distributed across children with ONE consolidated References list on the last
            # child, so per-page reconciliation is expected to be partial — downgrade to a warn.
            split = bool(re.search(r'Part\s+\d+\s+of\s+\d+', c))
            bucket = warns if split else fails
            if missing:
                bucket.append(f"reference(s) {missing} have no in-text marker on this page"
                              + (" (consolidated across split parts)" if split else " (dropped marker)"))
            if extra and not split:
                fails.append(f"marker(s) {extra} have no References entry (list has {start}..{start+n_refs-1})")
        elif marker_nums and not ol:
            warns.append(f"{len(marker_nums)} footnote marker(s) but no References list detected")
        elif ol and not marker_nums:
            warns.append(f"References list of {n_refs} but no in-text markers")

    # 6. upload placeholders (ship-blocker reminder) ----------------------------
    ph = c.count('REPLACE_AFTER_UPLOAD')
    if ph:
        warns.append(f"{ph} REPLACE_AFTER_UPLOAD placeholder(s) — upload + swap before paste")

    # 7. images: equations first, then alt-text quality ------------------------
    # Tags are read quote-aware (B.IMG_TAG), so markup the old CMS left inside an alt cannot split one.
    eq_cache = None
    for tag in B.IMG_TAG.findall(c):
        attrs = B.img_attrs(tag)
        if B.is_equation_image(attrs):
            problem = B.check_equation_tag(attrs)
            if problem:
                fails.append(f"equation image: {problem}")
                continue
            if eq_cache is None:
                eq_cache, eq_reviews = E.load_cache(), E.load_reviews()
            latex = attrs["data-equation-content"]
            state = E.status(latex, eq_cache)
            if state == "failed":
                fails.append(f"equation does not render in Canvas ({eq_cache[latex].get('detail', '')}): {latex[:50]}")
            elif state == "unverified":
                (warns if ALLOW_UNVERIFIED_EQ else fails).append(
                    f"equation not yet verified against Canvas's renderer (run equations.py verify): {latex[:50]}")
            if not E.reviewed(latex, eq_reviews):
                (warns if ALLOW_UNREVIEWED_EQ else fails).append(
                    f"equation not reviewed: run the equation checkers (prompts/2-verification-review.md) "
                    f"and record their sign-off with equations.py approve: {latex[:50]}")
            for w in B.lint_latex(latex):
                warns.append(f"equation check: {w} ({latex[:40]})")
            continue
        if B.is_bitmap_equation(attrs):
            fails.append(f"bitmap equation {B.img_locator(attrs)} (an old-CMS picture that no longer loads): "
                         f"convert it with an `equations` entry (equations.py sweep drafts it)")
            continue
        if B.is_latex_picture(attrs):
            fails.append(f"picture of an equation {B.img_locator(attrs)} (it displays, but its alt is raw LaTeX"
                         + (", cut off" if B.alt_damage(attrs.get('alt')) else "")
                         + "): convert it with an `equations` entry (equations.py sweep drafts it)")
            continue
        if any('<' in v for v in attrs.values()):
            fails.append(f"markup inside an image attribute: {tag[:70]}")
            continue
        alt = attrs.get("alt")
        dec = attrs.get("data-decorative") == "true"
        if alt is None:
            fails.append("img with NO alt attribute at all")
        elif alt and dec:
            fails.append(f"img flagged decorative but has alt text: \"{alt[:40]}\"")
        elif alt and re.search(r'\$|\\[a-zA-Z]+|\^\{|_\{', alt):
            fails.append(f"raw-LaTeX alt text: \"{alt[:40]}\"")
        elif alt and re.match(r'^\S+\.(?:png|jpe?g|gif|svg)$', alt.strip(), re.I):
            fails.append(f"filename-as-alt: \"{alt}\"")
    empty_informative = len(re.findall(r'<img\b(?![^>]*data-decorative)[^>]*\balt=""', c))
    if empty_informative:
        warns.append(f"{empty_informative} img(s) with empty alt and NOT flagged decorative "
                     f"(retained-image alt text is NOT auto-fixed — request an alt-text pass to write it)")

    # 8. mixed-content image srcs ----------------------------------------------
    httpimg = re.findall(r'<img\b[^>]*\bsrc="http://[^"]+"', c)
    if httpimg:
        fails.append(f"{len(httpimg)} image(s) with http:// src (Canvas blocks mixed content)")

    # 9. relic / cruft scan -----------------------------------------------------
    for pat, label in RELIC_FAIL:
        if re.search(pat, c):
            fails.append(f"relic: {label}")
    for pat, label in RELIC_WARN:
        if re.search(pat, c):
            warns.append(f"possible relic: {label}")

    # 10. leftover export refs --------------------------------------------------
    lv = c.count('viewer/files/')
    if lv:
        fails.append(f"{lv} leftover 'viewer/files/' ref(s) (un-canvasified image)")

    # 11. duplicated passages (same long paragraph text repeated on the page) ---
    paras = [visible(m) for m in re.findall(r'<p\b[^>]*>(.*?)</p>', c, re.S)]
    seen = collections.Counter(p for p in paras if len(p) > 140)
    for txt, n in seen.items():
        if n > 1:
            warns.append(f"paragraph repeated {n}x: \"{txt[:50]}…\"")

    return name, fails, warns


# Skip archive/working copies and *other* deliverable trees nested below the target — matched against
# the path RELATIVE to the scan root, so pointing the gate AT an upgradesV2/ tree still scans it, but
# pointing at a parent that merely CONTAINS upgradesV2/upgradesV3 does not silently pull them in.
_SKIP_REL = re.compile(r'/(?:_backup[^/]*|_v\d+-baseline|_v1-baseline|_work|_live-html|upgradesV\d+|\.[^/]*)/')

def _scan_tree(root):
    """Every *--FULL-PAGE.html under root (any depth, e.g. Module-*/full-page AND overviews/full-page),
    excluding archive dirs and other nested deliverable trees. No silent under-coverage."""
    out = []
    for f in glob.glob(f"{root}/**/*--FULL-PAGE.html", recursive=True):
        rel = '/' + os.path.relpath(f, root).replace(os.sep, '/')
        if not _SKIP_REL.search(rel):
            out.append(f)
    return sorted(out)

def collect_files(arg):
    if arg and os.path.isfile(arg):
        return [arg]
    if arg and os.path.isdir(arg):
        return _scan_tree(arg)
    if arg and arg in B.MODULES:
        return sorted(glob.glob(f"{B.paths(arg)['full']}/*--FULL-PAGE.html"))
    # default: every deliverable tree under BASE
    return _scan_tree(B.BASE)


def main():
    args = [a for a in sys.argv[1:]]
    global TARGET_CID, ALLOW_DIGIT_EN_DASH, ALLOW_UNVERIFIED_EQ, ALLOW_UNREVIEWED_EQ
    if '--cid' in args:
        i = args.index('--cid'); TARGET_CID = args[i + 1]; del args[i:i + 2]
    if '--allow-digit-endash' in args:   # per-course policy: keep "5–10"-style ranges, flag other en dashes
        ALLOW_DIGIT_EN_DASH = True; args.remove('--allow-digit-endash')
    if '--allow-unverified-equations' in args:   # offline work only: unverified equations warn, not fail
        ALLOW_UNVERIFIED_EQ = True; args.remove('--allow-unverified-equations')
    if '--allow-unreviewed-equations' in args:   # drafts only: unreviewed equations warn, not fail
        ALLOW_UNREVIEWED_EQ = True; args.remove('--allow-unreviewed-equations')
    arg = args[0] if args else None

    files = collect_files(arg)
    if not files:
        print("No *--FULL-PAGE.html files found. Configure BASE/MODULES in build_lib.py, "
              "or pass a folder/file path. (This is expected in the un-configured template.)")
        return 0

    all_ids = collections.Counter()
    for f in files:
        all_ids.update(re.findall(r'/courses/(\d+)/', B.read_text(f)))
    cid = TARGET_CID or (all_ids.most_common(1)[0][0] if all_ids else None)

    total_fail = 0
    print(f"GATE: {len(files)} page(s); expected course id = {cid or '(none found)'}\n")
    for f in files:
        name, fails, warns = check_page(f)
        c = B.read_text(f)
        stray = {i for i in re.findall(r'/courses/(\d+)/', c)} - {cid}
        if stray:
            fails.insert(0, f"stray course id(s): {', '.join(sorted(stray))} (expected {cid})")
        if fails or warns:
            print(f"— {name}")
            for x in fails: print(f"    FAIL  {x}")
            for x in warns: print(f"    warn  {x}")
        total_fail += len(fails)

    print()
    if total_fail:
        print(f"GATE FAILED: {total_fail} ship-blocker(s). Fix at the spec/config (or bespoke HTML) "
              f"layer, rebuild, re-attach, and re-run.")
        return 1
    print("GATE PASSED: no ship-blockers. (Review any warns above.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
