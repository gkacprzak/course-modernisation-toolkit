# Prompt 0 — Set up a new course (paste to a fresh assistant, then it pauses for you)

Fill the [SQUARE-BRACKET] blanks, paste the whole thing to an agent-capable assistant working in your
copy of this toolkit, and let it set up and then STOP for your sign-off. Do not let it revise pages yet.

---

You are helping me modernise a Canvas course to a current-[YEAR] text using the Course Modernisation
Toolkit in this directory. Read `README.md` and `house-style.md` here first — they define the method
and the hard rules. Follow the "MIDDLE-GROUND" contract: keep all original content and section order,
correct dated facts invisibly, add a hero + "What you'll be able to do" box + three core-concept
self-checks per content page, British/Australian spelling, no em/en dashes, every new fact
fetched-and-quoted and referenced (primary paper in ApJ format + a Crossref-verified DOI where one
exists), best teaching image regardless of licence (PD/CC hotlink, copyright self-host, never hotlink
copyright), preserve any glossary links.

The course is: **[COURSE NAME / CODE]**.
- Offline export (READ-ONLY, never edit): `[ABSOLUTE PATH]/viewer/course-data.js` (a
  `window.COURSE_DATA = {…}` JSON blob; images in the sibling `viewer/files/`).
- Live Canvas course id: **[ID]** (the number after `/courses/` in the browser). If you are not sure,
  ask me — do not trust the ids inside the export.
- Project folder to build in: `[ABSOLUTE PATH TO A NEW EMPTY FOLDER]`.

Please SET UP the project and then PAUSE. Specifically:

1. **Inspect the export.** Parse `course-data.js` and list every module, every content page (title +
   character count + image count), and where any course-specific / co-coded content shows up. Flag
   obvious link rot and dated facts you notice in passing. Use this parse:
   ```python
   import json, re
   raw = open("[ABSOLUTE PATH]/viewer/course-data.js", encoding="utf-8").read()
   d = json.loads(raw[len("window.COURSE_DATA = "):].rstrip().rstrip(";"))
   for m in d["modules"]:
       pages = [it for it in m.get("items", []) if it.get("type") == "WikiPage"]
       print(f'{m["name"]}: {len(pages)} pages')
       for it in m.get("items", []):
           if it.get("type") == "ContextModuleSubHeader":       # a heading, with its Canvas indent
               print(f'  # {it.get("title")}  [indent {it.get("indent") or 0}]')
           elif it.get("type") == "WikiPage":
               c = it.get("content") or ""
               print(f'  - {it["title"]}  [{len(c)} ch, {len(re.findall(chr(60)+"img", c))} img]')
   ```

2. **Propose a module mapping** — how the pages group into deliverable folders (usually one per
   fortnight or section). A fortnight is a Canvas module, or a heading (`#` above) inside one Canvas
   module; give each its exact Canvas name, which `scripts/extract_pages.py` takes later. A heading's
   pages run to the next heading at the same indent or less, so if a fortnight holds a sub-heading at its
   own indent, tell me: that fortnight's pages are extracted by hand. Show it to me and adjust on my
   feedback.

3. **Wire the toolkit:** in `scripts/build_lib.py` set:
   - `BASE`, my project folder;
   - `EXPORT_REL`;
   - `CANVAS_HOST`, the Canvas host in my browser's address bar, e.g. `swinburne.instructure.com`.
     Equations are drawn and checked there, and the export's images are turned into live links with it.

   Also set `EXPORT` in `scripts/extract_pages.py`, and fill the `MODULES` registry with the agreed
   mapping (one row per group). Then run `python3 scripts/init_structure.py` to create every folder,
   and `python3 -m unittest discover -s tests` to check the copy works (the tests ignore these
   settings).

4. **Create the drop-zone + the resume journal:** for every content page make an empty placeholder at
   `_live-html/<slug>/<page-slug>.html`, and a per-module `_PASTE-HERE.md` mapping filename ↔ Canvas
   page (use the toolkit's templates). Name each file exactly as `scripts/extract_pages.py` names that
   page (its `slugify` of the Canvas page title, e.g. "Weeks 5&6 - Overview" → `weeks-5-6-overview.html`),
   so the paste file, the extracted page and the page's spec/build/refs all share one name. Explain
   that I will paste each page's LIVE Canvas HTML into these files, and why the full-page must be built
   from live HTML (the export's image ids are not always live — show me the
   `grep -oE 'api/v1/courses/[0-9]+'` detection check). Also copy
   `templates/RESUME.template.md` to `RESUME.md` at the project root and fill its header (course, live
   id, dash policy) — it is the running journal that, with `python3 scripts/progress.py`, lets any
   later session resume exactly where we stopped (see `prompts/resume.md`).

5. **Give me a short ACTION PLAN:** the module/page build order, the biggest risks (scale, image
   licensing, link rot, any co-coding), roughly how you'll batch the work, and what you need from me
   (live HTML per page, the confirmed course id, any scope calls). Then STOP and wait for my sign-off.
   Do NOT start revising pages yet.
