#!/usr/bin/env python3
"""Generic, module-parameterised page builder (MIDDLE-GROUND standard).

Usage:  python3 build_page.py <module> <key> [fullpage]
        e.g. python3 build_page.py 5 jupiter            -> mockup preview
             python3 build_page.py 5 jupiter fullpage   -> paste-ready Canvas page

Consumes, for module N:
  _work/specs/module-N/<key>.json     verified research spec (outdated/additions/objectives/self_checks)
  _work/module-N/build_<key>.json     per-page build data (hero + figure placements + image urls)
and writes to  Module-N-.../mockups/<key>--MIDDLE-GROUND.html  or  full-page/<key>--FULL-PAGE.html.
The mockup is built from the export (_work/module-N/<key>.html); the full page from the live HTML
(_live-html/module-N/<live>.html). The edits themselves live in build_lib.apply_page, which the
redline (build_redline.py) shares, so the review view always shows exactly what ships.

build_<key>.json shape (annotated in templates/README.md):
{
  "live": "topic-3-example-page",               # basename in _live-html/module-N/ (the page's slug)
  "hero": {"module","section","title","hook","url","credit","bg_pos"},
  "figures": [ {"mode":"after"|"replace_figure"|"replace_img"|"replace_after_heading",
                "anchor"/"old_marker"/"old_src": "...", "is_heading": true?, "nth": N?,
                "hotlinkable", "filename","url","alt","caption","credit"} ]
}
All anchors are matched with the tag/whitespace/entity-tolerant matcher in build_lib. Exits 1, writing
nothing, if any edit cannot be placed exactly once.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B
import equations as E


def build(mod, key, mode="mockup"):
    """Build one page in `mode` ("mockup" or "fullpage"). Returns the exit code: 0 written, 1 refused."""
    if mode not in ("mockup", "fullpage"):
        print(f"unknown mode {mode!r} (use 'fullpage' or leave it out for the mockup)")
        return 1
    P = B.paths(mod)
    spec = B.load_json(f"{P['specs']}/{key}.json")
    cfg = B.load_json(f"{P['work']}/build_{key}.json")
    export = f"{P['work']}/{spec['_file']}.html"
    if mode == "fullpage":
        live = f"{P['live']}/{cfg['live']}.html"
        c = B.read_text(live)
        if not c.strip():
            print(f"!!! {live} is empty: paste the page's live Canvas HTML into it first "
                  f"(Canvas: Edit -> </> -> select all -> copy).")
            return 1
        c = B.normalise_entities(c)
        # The full page ships, but reviewers see the mockup/redline, which are built from the export.
        # If the two sources would get the hero differently, stop rather than ship an unreviewed page.
        title = cfg["hero"]["title"]
        live_mode = B.find_hero(c, title).mode
        want = cfg.get("hero_mode")
        if want and want != live_mode:
            print(f"!!! hero: the live HTML gives \"{live_mode}\" but the build config pins "
                  f"hero_mode=\"{want}\" (one of {', '.join(B.HERO_MODES)}).")
            return 1
        if not want and os.path.exists(export):
            exp_mode = B.find_hero(B.read_text(export), title).mode
            if exp_mode != live_mode:
                print(f"!!! hero: the live HTML gives \"{live_mode}\" but the export (which the mockup and "
                      f"redline show) gives \"{exp_mode}\". Check the top of both files; to ship the live "
                      f"result anyway, set \"hero_mode\": \"{live_mode}\" in build_{key}.json.")
                return 1
    else:
        c = B.read_text(export)

    notes = []
    c, report = B.apply_page(c, spec, cfg, mode, mod, notes=notes)
    for n in notes:
        print(f"    note: {n}")
    if report:
        print("!!! UNAPPLIED / AMBIGUOUS:")
        for r in report:
            print(f"    count={r[1]}  {r[0]}")
        return 1

    # Equations: refuse LaTeX Canvas is already known not to render, and (full page) refuse LaTeX that
    # differs from what the export-built mockup and redline showed the reviewers.
    eqs = B.page_equations(c)
    if eqs:
        cache = E.load_cache()
        bad = [x for x in dict.fromkeys(eqs) if E.status(x, cache) == "failed"]
        if bad:
            print("!!! equation(s) that Canvas could not render (fix the LaTeX in the spec):")
            for x in bad:
                print(f"    {x}   [{cache[x].get('detail', '')}]")
            return 1
        unverified = sum(1 for x in dict.fromkeys(eqs) if E.status(x, cache) == "unverified")
        if unverified:
            print(f"    note: {unverified} equation(s) not yet verified; run equations.py verify {mod} "
                  f"after the full-page build (the gate refuses unverified equations)")
        for x in dict.fromkeys(eqs):
            for w in B.lint_latex(x):
                print(f"    note: equation check: {w} ({x[:40]})")
    if mode == "fullpage" and os.path.exists(export):
        exp_c, exp_report = B.apply_page(B.read_text(export), spec, cfg, "mockup", mod, notes=[])
        if not exp_report and B.page_equations(exp_c) != eqs:
            ex = B.page_equations(exp_c)
            first = next((i for i, (a, b) in enumerate(zip(ex, eqs)) if a != b), min(len(ex), len(eqs)))
            print(f"!!! equations: the live page gives {len(eqs)} equation(s) and the export {len(ex)}, first "
                  f"differing at #{first + 1}: live {eqs[first] if first < len(eqs) else '-'!r} / export "
                  f"{ex[first] if first < len(ex) else '-'!r}. The mockup and redline show the export, so "
                  f"give that image an explicit `equations` entry and rebuild.")
            return 1

    if mode == "fullpage":
        out = f"{P['full']}/{key}--FULL-PAGE.html"
        leftover = B.write_fullpage(c, out)
        print(f"Wrote {out} ({len(c)} chars) | leftover viewer/files refs: {leftover}")
        ph = c.count("REPLACE_AFTER_UPLOAD")
        if ph:
            print(f"    NOTE: {ph} REPLACE_AFTER_UPLOAD placeholder(s) to self-host.")
    else:
        out = f"{P['mock']}/{key}--MIDDLE-GROUND.html"
        print(f"Wrote {out} ({B.write_mockup(c, out, spec['_title'])} chars)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(build(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "mockup"))
