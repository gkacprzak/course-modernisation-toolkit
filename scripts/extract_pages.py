#!/usr/bin/env python3
"""Extract Canvas page HTML from the offline export's course-data.js.

Usage: python3 extract_pages.py "<Canvas module or heading>" /out/dir
  e.g. python3 extract_pages.py "Module 3 - Weeks 5&6" _work/module-3      (a fortnight is a Canvas module)
       python3 extract_pages.py "Weeks 5&6" _work/module-3                 (a fortnight is a heading
                                                                           inside a Canvas module)
The name picks one Canvas module (all its pages) or one heading inside a module (the pages under it, up
to the next heading at its level, which it names). It is matched as whole words, ignoring case ("Module 1" does not match "Module 10");
a name that is exactly one module's or heading's is always that one (a module and a heading with the
same name count as one when they hold the same pages; otherwise the module is taken, and it says so). A name that matches nothing, or more
than one module or heading, is refused with the candidates listed, and so are two pages that would get
the same file name, an empty selection, and an output folder that already holds pages outside the
selection (the equation sweep and review read every page there). Nothing is written when it refuses
(exit 1; a missing or blank name prints the usage line, exit 2).
Writes one <slug>.html (+ a readable <slug>.txt) per WikiPage, plus a manifest.json. A relative /out/dir
(e.g. _work/module-4) is taken from the project folder (build_lib.BASE), like every other script's paths,
so the pages land in the same place whichever folder the command is run from; before BASE is set, from
the current folder.
"""
import json, re, sys, os, html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B

EXPORT = "/ABSOLUTE/PATH/TO/YOUR-CANVAS-EXPORT-FOLDER/viewer/course-data.js"   # <-- EDIT THIS

def load():
    raw = B.read_text(EXPORT)
    raw = raw[len("window.COURSE_DATA = "):].rstrip().rstrip(";")
    return json.loads(raw)

def slugify(t):
    t = re.sub(r"[–—:]", " ", t)
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return re.sub(r"-+", "-", t)

def resolve_outdir(outdir):
    if os.path.isabs(outdir) or not os.path.isdir(B.BASE):
        return outdir
    return os.path.join(B.BASE, outdir)

HEADING = "ContextModuleSubHeader"


def _norm(t):
    return re.sub(r"\s+", " ", t or "").strip().lower()


def sections(d):
    """Every place a fortnight can live: (kind, name, module name, its WikiPage items, the heading it stops
    at). A module holds all its pages; a heading holds the pages after it, up to the next heading at its
    level or above (Canvas "indent"), so a deeper sub-heading does not cut it short. A sub-heading at the
    same level does, which is why the build prints where a heading's pages stop."""
    out = []
    for m in d["modules"]:
        items = m.get("items", [])
        out.append(("module", m["name"], m["name"], [it for it in items if it.get("type") == "WikiPage"], None))
        for i, it in enumerate(items):
            if it.get("type") == HEADING:
                pages, stop = [], None
                for nxt in items[i + 1:]:
                    if nxt.get("type") == HEADING and (nxt.get("indent") or 0) <= (it.get("indent") or 0):
                        stop = nxt.get("title", "")
                        break
                    if nxt.get("type") == "WikiPage":
                        pages.append(nxt)
                out.append(("heading", it.get("title", ""), m["name"], pages, stop))
    return out


def select(d, match):
    """(the one module or heading `match` names, a note or None), or (None, why not). When several are
    called exactly `match` (a module and its first heading, say), they are one choice if they hold the
    same pages; otherwise the module is taken if there is exactly one. The note says which was taken."""
    secs = sections(d)
    exact = [s for s in secs if _norm(s[1]) == _norm(match)]
    words = re.compile(r"(?<!\w)" + re.escape(_norm(match)) + r"(?!\w)")
    found = exact or [s for s in secs if words.search(_norm(s[1]))]
    if len(found) == 1:
        return found[0], None
    where = lambda s: f'  {s[0]} "{s[1]}"' + (f' (in module "{s[2]}")' if s[0] == "heading" else "")
    if not found:
        return None, (f'nothing in the export is called "{match}". Canvas modules and headings:\n'
                      + "\n".join(where(s) for s in secs))
    if len(exact) > 1:
        modules = [s for s in exact if s[0] == "module"]
        same = len({tuple((p.get("id"), p.get("title")) for p in s[3]) for s in exact}) == 1
        if same or len(modules) == 1:
            pick = modules[0] if modules else exact[0]
            return pick, (f'{len(exact)} modules or headings are called exactly "{match}"'
                          + (" and hold the same pages" if same else "") + f'; took the {pick[0]}'
                          + (f' in module "{pick[2]}"' if pick[0] == "heading" else ""))
        return None, (f'{len(exact)} modules or headings are called exactly "{match}", so it cannot pick one; '
                      f'extract the pages by hand:\n' + "\n".join(where(s) for s in exact))
    return None, (f'"{match}" matches {len(found)} modules or headings; give the full name of one:\n'
                  + "\n".join(where(s) for s in found))


USAGE = 'Usage: python3 scripts/extract_pages.py "<Canvas module or heading>" <output folder, e.g. _work/module-3>'


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2 or not _norm(args[0]):
        print(USAGE)
        return 2
    match, outdir = args[0], resolve_outdir(args[1])
    d = load()
    sec, why = select(d, match)
    if not sec:
        print(f"Refused: {why}\nNothing was written.")
        return 1
    kind, name, module, pages, stop = sec
    where = f'{kind} "{name}"'
    if not pages:
        print(f"Refused: {where} has no pages. Nothing was written.")
        return 1
    slugs = {}
    for it in pages:
        slugs.setdefault(slugify(it.get("title") or ""), []).append(it.get("title") or "")
    if "" in slugs:
        bad = [t for t in slugs[""] if t.strip()]
        print(f"Refused: in {where}, "
              + (f'the title "{bad[0]}" gives an empty file name (no letters A-Z or digits)' if bad
                 else "a page has no title to name its file by")
              + "; extract it by hand. Nothing was written.")
        return 1
    clash = {k: v for k, v in slugs.items() if len(v) > 1}
    if clash:
        print(f'Refused: in {where}, pages would share a file name: '
              + "; ".join(f'{k}.html <- ' + " / ".join(f'"{t}"' for t in v) for k, v in clash.items())
              + ". Rename one in Canvas, or extract the pages by hand. Nothing was written.")
        return 1
    others = sorted(f for f in (os.listdir(outdir) if os.path.isdir(outdir) else [])
                    if f.endswith(".html") and f[:-5] not in slugs)
    if others:
        print(f"Refused: {outdir} already holds page(s) that {where} does not include: {', '.join(others)}. "
              f"The equation sweep and review read every page there, so delete them (and their .txt) or "
              f"extract into an empty folder. Nothing was written.")
        return 1
    if why:
        print(f"Note: {why}.")
    print(f'{kind.capitalize()} "{name}"' + (f' (in module "{module}")' if kind == "heading" else "")
          + f": {len(pages)} page(s)"
          + ((f', up to the heading "{stop}" (the next at its level): check that is where this fortnight ends'
              if stop else ", to the end of the module") if kind == "heading" else ""))
    os.makedirs(outdir, exist_ok=True)
    manifest = []
    for it in pages:
        c = it.get("content") or ""
        slug = slugify(it["title"])
        path = os.path.join(outdir, slug + ".html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(c)
        # readable text for quick reference
        txt = re.sub(r"<[^>]+>", " ", c)
        txt = re.sub(r"\s+", " ", html.unescape(txt)).strip()
        with open(os.path.join(outdir, slug + ".txt"), "w", encoding="utf-8") as f:
            f.write(txt)
        imgs = [s.split("?")[0].replace("viewer/files/", "")
                for s in re.findall(r'<img[^>]+src="([^"]+)"', c)]
        manifest.append({
            "module": module, "heading": name if kind == "heading" else None, "id": it.get("id"),
            "title": it["title"], "slug": slug, "chars": len(c), "n_images": len(imgs),
            "images": imgs, "html_file": slug + ".html", "text_file": slug + ".txt",
        })
        print(f"  {slug}.html  ({len(c)} chars, {len(imgs)} imgs)")
    with open(os.path.join(outdir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Wrote {len(manifest)} pages + manifest.json to {outdir}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
