#!/usr/bin/env python3
"""Real-data check of the equations feature on a whole Canvas export (not part of the unit tests).

Usage:  python3 tests/realdata_equations.py <path/to/viewer/course-data.js> [--verify]

Reads the export only (nothing in it is changed). For every content page it:
  1. sweeps for pictures of equations (retired-CMS bitmaps, pictures kept in the course files whose alt
     is LaTeX, one-symbol pictures), Canvas equation images and shape-only candidates;
  2. runs the automatic checks (lint and reaction balance) on every equation found;
  3. drafts the `equations` list the sweep would print, and converts a temporary copy of the page with
     it (the same apply_equations + finalise the build uses). Pictures whose alt was cut off have no
     LaTeX to draft, so they are left and reported;
  4. runs the gate on that copy and counts equation-related failures. The recorded review is a human
     step, so unreviewed equations count as warnings here (as `gate.py --allow-unreviewed-equations`).
With --verify it also asks Canvas's public renderer (https://<CANVAS_HOST>/equation_images/..., no
login, GET only) to draw every distinct LaTeX string, so the gate's verification check is real.
Without it, unverified equations are counted as warnings (as `gate.py --allow-unverified-equations`).
"""
import collections, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "scripts")))
sys.dont_write_bytecode = True
import build_lib as B
import equations as E
import gate


def pages(export_js):
    with open(export_js, encoding="utf-8") as f:
        raw = f.read()
    data = json.loads(raw[raw.index("{"):].rstrip().rstrip(";"))
    for m in data["modules"]:
        for it in m.get("items", []):
            if it.get("type") == "WikiPage" and it.get("content"):
                yield m["name"], it["title"], it["content"]


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__); return 2
    export_js, live_verify = argv[0], "--verify" in argv
    base = os.path.realpath(tempfile.mkdtemp(prefix="cmt-realdata-"))
    saved_base, B.BASE = B.BASE, base               # the verification cache lives in the temp folder
    try:
        kinds, needs, shapes, latexes, conv_pages, lints = collections.Counter(), [], [], [], [], []
        for module, title, html_ in pages(export_js):
            items = E.scan(html_)
            if not items:
                continue
            kinds.update(it["kind"] for it in items)
            print(f"\n== {module} / {title}")
            for it in items:
                size = f"{it['w']}x{it['h']}" if it["w"] and it["h"] else "size ?"
                if it["kind"] in ("bitmap", "picture"):
                    state = ("BROKEN " if it["broken"] else "PICTURE ") + ("READY" if not it["problem"] else
                             "CUT OFF: read it from the picture" if it["damaged"] else "NEEDS LATEX")
                    if it["problem"]:
                        needs.append((title, it["locator"], it["suggestion"], it["damaged"]))
                elif it["kind"] == "symbol":
                    state = f"SYMBOL, type it as text: {it['text']}"
                elif it["kind"] == "equation":
                    state = "CANVAS EQUATION" + (f", PROBLEM: {it['problem']}" if it["problem"] else "")
                else:
                    state = "shape only"
                    shapes.append((title, it["locator"], size))
                print(f"  [{state}] {it['locator']} {size}  {it['latex'] or it['suggestion'] or ''}")
                for w in it["lint"]:
                    print(f"      check: {w}")
                    lints.append((title, it["locator"], w))
            entries = [e for e in E.draft_entries(items) if e.get("text") or e.get("latex")]
            if entries:
                print('  draft "equations": ' + json.dumps(entries))
                report, notes = [], []
                c = B.apply_equations(html_, {"equations": entries}, "fullpage", B.Plain(), report, notes)
                c = B.finalise(c, {})
                latexes += B.page_equations(c)
                conv_pages.append((title, c, report))
        print("\n" + "=" * 70)
        print(f"broken retired-CMS pictures: {kinds['bitmap']} equation(s) and "
              f"{kinds['symbol']} one-symbol picture(s) (typed as text); pictures kept in Canvas with LaTeX alt: "
              f"{kinds['picture']}; Canvas equation images already present: {kinds['equation']}; "
              f"shape-only candidates: {len(shapes)}")
        for t, loc, sug, cut in needs:
            print(f"  {'CUT OFF' if cut else 'NEEDS LATEX'}: {t} {loc}" + (f"; suggested repair: {sug}" if sug else
                                                                            "; read the equation from the picture"))
        for t, loc, size in shapes:
            print(f"  shape only (review): {t} {loc} {size}")
        print(f"automatic checks raised {len(lints)} warning(s)")
        for t, loc, w in lints:
            print(f"  {t} {loc}: {w}")
        distinct = list(dict.fromkeys(latexes))
        print(f"converted on temporary copies: {len(latexes)} equation images, {len(distinct)} distinct LaTeX strings")

        if live_verify:
            print(f"\nverifying against https://{B.CANVAS_HOST}/equation_images/ ...")
            code, _ = E.verify_all(distinct)
        else:
            gate.ALLOW_UNVERIFIED_EQ = True
        gate.ALLOW_UNREVIEWED_EQ = True

        eq_fails, eq_warns, other = collections.Counter(), collections.Counter(), 0
        tmp = os.path.join(base, "pages")
        os.makedirs(tmp)
        for i, (title, c, report) in enumerate(conv_pages):
            if report:
                print(f"  BUILD REPORT on {title}: {report}")
            path = os.path.join(tmp, f"p{i:02d}--FULL-PAGE.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(c)
            _, fails, warns = gate.check_page(path)
            for f_ in fails:
                if "equation" in f_ or "LaTeX" in f_:
                    eq_fails[f_.split(":")[0][:60]] += 1
                else:
                    other += 1
            for w in warns:
                if "equation" in w:
                    eq_warns[w.split(":")[0][:40]] += 1
        print(f"\ngate on the converted copies: equation FAILs {sum(eq_fails.values())} {dict(eq_fails)}; "
              f"equation warns {sum(eq_warns.values())} {dict(eq_warns)}; other FAILs (not about equations) {other}")
        return 1 if eq_fails else 0
    finally:
        B.BASE = saved_base
        gate.ALLOW_UNVERIFIED_EQ = gate.ALLOW_UNREVIEWED_EQ = False
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
