#!/usr/bin/env python3
"""Where-are-we status for a modernisation run — self-truthing, derived from the artifacts on disk
(not a hand-updated file that can go stale when a session dies mid-write).

Use it to (a) resume smoothly after a session/usage limit, and (b) generate the status you show the
user at each "happy to proceed?" checkpoint.

For every page it reports, per module:
  live   spec  bld  ref  page  refs  gate      key   stage
where live is y (pasted) / empty (placeholder awaiting the paste) / . (no drop-zone file), refs is
whether the page's references are attached (- when its refs file lists none), and the stage runs
  TODO -> AWAITING PASTE -> partial -> AUTHORED (spec+build+refs) -> BUILT -> DONE
(DONE = full page built, references attached, gate clean). Pages come from the authored files AND the
drop-zone, so a page nobody has started yet still shows up. A module's optional "light_touch" list in
MODULES names overview/reflection pages that don't get the full build; they are listed, not counted.
It ends with a summary and the NEXT unfinished page, so a fresh session knows exactly where to pick up.

Usage:
  python3 scripts/progress.py            # all modules in MODULES
  python3 scripts/progress.py 5          # one module
  python3 scripts/progress.py --json     # also write PROGRESS.json snapshot at BASE
"""
import sys, os, glob, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B
try:
    import gate as _gate
except Exception:
    _gate = None


def live_name(P, key):
    """The drop-zone basename a page builds from (its build config's "live", else the key itself)."""
    bp = f"{P['work']}/build_{key}.json"
    if os.path.exists(bp):
        try:
            return B.load_json(bp).get("live", key)
        except Exception:
            return key
    return key


def keys_for(P, light=()):
    """Page keys for a module: every spec / build-config / full-page stem, plus every drop-zone file
    that no build config claims (a page not started yet). Light-touch pages are left out."""
    ks, claimed = set(), set()
    for f in glob.glob(f"{P['specs']}/*.json"):
        ks.add(os.path.basename(f)[:-5])
    for f in glob.glob(f"{P['work']}/build_*.json"):
        k = os.path.basename(f)[len('build_'):-5]
        ks.add(k); claimed.add(live_name(P, k))
    for f in glob.glob(f"{P['full']}/*--FULL-PAGE.html"):
        ks.add(os.path.basename(f)[:-len('--FULL-PAGE.html')])
    for f in glob.glob(f"{P['live']}/*.html"):
        stem = os.path.basename(f)[:-5]
        if stem not in claimed:
            ks.add(stem)
    return sorted(k for k in ks if k not in light and live_name(P, k) not in light)


def live_state(P, key):
    p = f"{P['live']}/{live_name(P, key)}.html"
    if not os.path.exists(p):
        return '.'
    return 'y' if B.read_text(p).strip() else 'empty'


def page_status(P, key):
    ex = os.path.exists
    spec = ex(f"{P['specs']}/{key}.json")
    build = ex(f"{P['work']}/build_{key}.json")
    refs_path = f"{P['refs']}/{key}.json"
    refs = ex(refs_path)
    n_refs = len(B.included_refs(B.load_json(refs_path).get("refs", []))[0]) if refs else 0
    full = f"{P['full']}/{key}--FULL-PAGE.html"
    built = ex(full)
    live = live_state(P, key)
    attached, gate = None, '-'
    if built:
        c = B.read_text(full)
        attached = ('data-added-refs="1"' in c) if n_refs else None
        if _gate:
            try:
                _, fails, _ = _gate.check_page(full)
                gate = 'ok' if not fails else f'FAIL({len(fails)})'
            except Exception:
                gate = '?'
    if built:
        if attached is False:
            stage = 'BUILT, refs not attached'
        elif gate == 'ok':
            stage = 'DONE'
        else:
            stage = f'BUILT, gate {gate}'
    elif spec and build and refs:
        stage = 'AUTHORED' + ('' if live == 'y' else ', awaiting paste')
    elif spec or build or refs:
        stage = 'partial'
    else:
        stage = 'AWAITING PASTE' if live == 'empty' else ('TODO' if live == 'y' else 'TODO (no drop-zone file)')
    return dict(key=key, live=live, spec=spec, build=build, refs=refs, built=built,
                refs_attached=attached, gate=gate, stage=stage)


def yn(b):
    return '  y  ' if b else '  .  '


def run(mods):
    total = built = clean = done = light_n = 0
    pages, first_unfinished = [], None
    for mod in mods:
        try:
            P = B.paths(mod)
        except Exception:
            continue
        light = B.MODULES.get(str(mod), {}).get('light_touch', [])
        ks = keys_for(P, light)
        drop = glob.glob(f"{P['live']}/*.html")
        empty = [f for f in drop if not B.read_text(f).strip()]
        optional = sum(1 for f in empty if os.path.basename(f)[:-5] in light)   # overview: live HTML optional
        title = B.MODULES.get(str(mod), {}).get('deliver', f'module-{mod}')
        print(f"\n== Module {mod}  ({title})   drop-zone files: {len(drop)} ({len(empty) - optional} awaiting paste"
              + (f"; {optional} light-touch page(s) empty, which is fine" if optional else "") + ")")
        print(f"   {'live':>5} spec  bld  ref page refs {'gate':>8}   key  [stage]")
        for k in ks:
            s = page_status(P, k)
            s['module'] = mod
            pages.append(s)
            total += 1
            built += s['built']
            clean += s['gate'] == 'ok'
            done += s['stage'] == 'DONE'
            if first_unfinished is None and s['stage'] != 'DONE':
                first_unfinished = (mod, k, s['stage'])
            att = '-' if s['refs_attached'] is None else ('y' if s['refs_attached'] else 'NO')
            print(f"   {s['live']:>5}{yn(s['spec'])}{yn(s['build'])}{yn(s['refs'])}{yn(s['built'])}{att:>5} "
                  f"{s['gate']:>8}   {k}  [{s['stage']}]")
        for k in light:
            light_n += 1
            print(f"   {'':>5}{'':>20}{'':>14}   {k}  [light touch: not built by the toolkit]")
        if not ks and not light:
            print("   (no pages yet: create the drop-zone placeholders or author specs/build/refs to begin)")

    print(f"\nSUMMARY: {built}/{total} pages built; {done}/{total} DONE (references attached, gate-clean)"
          + (f"; {light_n} light-touch page(s) not counted." if light_n else "."))
    if first_unfinished:
        m, k, why = first_unfinished
        print(f"NEXT: module {m}  {k}  ({why})")
    else:
        print("NEXT: nothing outstanding — every page is built, referenced and gate-clean.")
    return dict(total=total, built=built, gate_clean=clean, done=done, pages=pages,
                next=(None if not first_unfinished else
                      {'module': first_unfinished[0], 'key': first_unfinished[1], 'why': first_unfinished[2]}))


def main():
    args = [a for a in sys.argv[1:]]
    want_json = '--json' in args
    if want_json:
        args.remove('--json')
    if '--allow-digit-endash' in args:   # match the course's dash policy so the gate column is honest
        args.remove('--allow-digit-endash')
        if _gate:
            _gate.ALLOW_DIGIT_EN_DASH = True
    if '--allow-unverified-equations' in args:   # mirror the gate's offline override
        args.remove('--allow-unverified-equations')
        if _gate:
            _gate.ALLOW_UNVERIFIED_EQ = True
    if '--allow-unreviewed-equations' in args:   # mirror the gate's drafts-only override
        args.remove('--allow-unreviewed-equations')
        if _gate:
            _gate.ALLOW_UNREVIEWED_EQ = True
    mods =[args[0]] if args else list(B.MODULES.keys())
    if not mods:
        print("No MODULES configured in build_lib.py (expected in the un-set-up template).")
        return 0
    summary = run(mods)
    if want_json:
        out = f"{B.BASE}/PROGRESS.json"
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=1)
        print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
