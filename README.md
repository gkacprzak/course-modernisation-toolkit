# Course Modernisation Toolkit

<p align="center">
  <a href="https://gkacprzak.github.io/course-modernisation-toolkit/"><img src="https://gkacprzak.github.io/course-modernisation-toolkit/guide-button.svg" alt="Open the step-by-step guide" width="420"></a>
</p>

<p align="center"><strong>New here? Start with the step-by-step guide.</strong><br>
It walks you through getting ready, setting up your course, building each fortnight and pasting it back into
Canvas. This README is the full reference.</p>

<p align="center">
  <a href="https://gkacprzak.github.io/course-modernisation-toolkit/"><img src="https://gkacprzak.github.io/course-modernisation-toolkit/guide-preview.png" alt="The step-by-step guide: click to open it" width="760"></a>
</p>

---

A reproducible method for **modernising a Canvas course, page by page, to a current-year text** that
reads as if it were never out of date, while keeping every original word, fact-checking every new
claim against a real source, and producing **paste-ready HTML** you drop straight back into Canvas.

It was built and proven on two astronomy units (one of 14 pages and a co-coded one of 19 pages,
Weeks 1-12), each rebuilt end to end and adversarially reviewed. Everything here is course-agnostic:
point it at your own course and follow the recipe.

You drive it through an **agent-capable AI coding assistant** (this was written for Claude Code / the
Claude Agent SDK, which can run the Python scripts, read files, and fan out background review agents).
Any assistant that can run shell commands and spawn sub-agents will do; the [prompts/](prompts/) are
written for that.

---

## What you get

- **A build engine** (`scripts/`, pure Python 3, no dependencies) that turns three small JSON files
  per page into a paste-ready Canvas page: it adds a hero banner, a "What you'll be able to do" box,
  three self-check questions, references/footnotes, and swapped/added figures, and it corrects dated
  facts *in place* using a tag-tolerant anchor matcher, then strips forbidden dashes and inlines all
  styling so it survives Canvas's save filter.
- **A drop-zone** for the page's live Canvas HTML (the true paste target).
- **A multi-agent review workflow** (research → fact-check → adversarial verification → image/link
  audit) that catches wrong numbers, unsupported claims, dead links and markup breaks before you ship.
- **Copy-paste prompts** ([prompts/](prompts/)) for each stage, and **annotated templates**
  ([templates/](templates/)) for every file you author.
- **A test suite** ([tests/](tests/), standard library only) that pins the engine's behaviour on two
  fixture pages, so a change to the scripts cannot silently alter what ships. See "Testing the engine".

The engine never edits Canvas or your export; it only writes files. You paste the results yourself.

---

## The editorial contract ("MIDDLE-GROUND")

Modernise each page so it reads as a **current text that was always up to date**, not an old page
with visible patches:

1. **Keep ALL the original content and section order.** Deepen and correct *within* the existing
   structure. Add a new sub-section only when genuinely new material has no home. No new pages, no
   resequencing.
2. **Invisible integration.** Never write "Since 2018", "NEW", or "Update". Weave modern facts into
   the existing sentences and captions.
3. **Then add exactly three things to every content page:** a **hero header**, a **"What you'll be
   able to do"** box, and **three self-check questions** on the page's core concepts.
4. **Everything is fact-checked and referenced.** A fabricated or wrong citation is worse than none.
   This is the credibility gate; never rush it.

Overview/intro/reflection pages get light touch only (typos, stale numbers), not the hero/box/checks.

Full rules: [house-style.md](house-style.md).

---

## Prerequisites

- **Python 3** (standard library only). Image optimisation uses macOS `sips` (optional).
- **An offline Canvas export** of your course. In Canvas, open the course's **Modules** page and click
  **Export Course Content**; Canvas builds a ZIP. Unzip it: the folder holds `index.html` and a
  `viewer/` folder with `course-data.js` (`window.COURSE_DATA = {…}` JSON) and `files/` (the images).
  This is your READ-ONLY content source.
  - **Use the Modules export, not Settings.** *Settings → Export Course Content* gives an `.imscc`
    (Common Cartridge) file, which has no `viewer/course-data.js`.
  - If the Modules page has no export button, tick *"Allow course content to be downloaded and viewed
    offline"* in the course Settings, or ask your Canvas administrator to enable offline export.
- **Access to the live course** in a browser (to copy each page's live HTML and to paste results back).
- **The live Canvas course id** — the number after `/courses/` in the address bar, e.g.
  `https://swinburne.instructure.com/courses/12345` → `12345`. Do not trust the ids inside the export;
  imported pages can carry a different source-course id.
- **An agent-capable AI assistant** to run the scripts and the review agents.

---

## One-time setup (per course)

1. **Copy this whole toolkit** next to your work, or work inside it. Then set the constants in
   [`scripts/build_lib.py`](scripts/build_lib.py):
   - `BASE` = absolute path to the project folder you'll build in (created in step 3).
   - `EXPORT_REL` = relative path from a `Module-N/mockups/` file up to your export's `viewer/files/`.
   - `CANVAS_HOST` = your Canvas host, as in your browser's address bar. It is already Swinburne's,
     `swinburne.instructure.com`.
     Equations are drawn and verified by that Canvas, and the gate checks equation addresses against it.
     It also turns the export's image ids into live image links when a page is built from export HTML.
   And set `EXPORT` in [`scripts/extract_pages.py`](scripts/extract_pages.py) to your export's
   `viewer/course-data.js`.
2. **Enumerate the export and agree a module mapping.** Have the assistant parse `course-data.js`
   and list every module, page and image count (snippet in [prompts/0-setup-kickoff.md](prompts/0-setup-kickoff.md)).
   Decide how the pages group into deliverable folders (usually one per fortnight/section). Fill the
   `MODULES` registry in `build_lib.py`, one row per group:
   `"1": {"slug": "module-1", "deliver": "Module-1-Intro"}`. Optionally list the module's
   overview/reflection pages (light touch, not built by the engine) so `progress.py` doesn't count
   them as unfinished: `"light_touch": ["weeks-1-2-overview"]`.
3. **Create the folders:** `python3 scripts/init_structure.py`. This reads `MODULES` and makes every
   deliverable + working folder (idempotent). It creates, under `BASE`:
   - `Module-N-<Topic>/` with `full-page/` (paste targets), `mockups/`, `changes-highlighted/`,
     `new-images/`, `snippets/`
   - `_work/<slug>/` (extracted HTML, build configs, `refs/`, `images/`) and `_work/specs/<slug>/`
   - `_live-html/<slug>/` (the drop-zone)
4. **Create the drop-zone files.** For each content page, create an empty placeholder at
   `_live-html/<slug>/<page-slug>.html` and a per-module `_PASTE-HERE.md` mapping filename ↔ Canvas
   page. Name each file as `extract_pages.py` names the page (its `slugify` of the Canvas title, e.g.
   "Weeks 5&6 - Overview" → `weeks-5-6-overview.html`), so every file for a page shares one name
   (template: [templates/_PASTE-HERE.template.md](templates/_PASTE-HERE.template.md) and
   [templates/live-html-HOW-TO.md](templates/live-html-HOW-TO.md)).

`init_structure.py --dry` shows what it would create without writing.

---

## Why live HTML per page (the one rule people skip)

Build each page's **full-page (paste target) from its LIVE Canvas HTML**, not from the export. The
export's image references are not always the live ones: imported pages get re-hosted under different
Canvas file ids, so an export-built full-page can show broken images to students.

- **Detection:** `grep -oE 'api/v1/courses/[0-9]+' <export-page>.html | sort -u`. If every id is your
  live course id, the export matches live and you *could* build from the export. If any other id
  appears, that page **must** be built from the live HTML.
- **When in doubt, always use the live HTML** — it is the safe source of truth.
- **Mockups build from the export** and are always fine for review (local image paths render).

You (the human) paste each page's live HTML into `_live-html/<slug>/<page>.html`: open the page in
Canvas → **Edit** → the **`</>`** (HTML) button → select-all → copy → paste over the placeholder.

---

## The per-module recipe (the proven loop)

Run this once per module. The copy-paste version is [prompts/1-build-a-module.md](prompts/1-build-a-module.md).

1. **Drop live HTML.** You paste each content page's live Canvas HTML into `_live-html/<slug>/`.
   Verify the course-id check above passes.
2. **Extract + digest.** Pull the pages from the export into `_work/<slug>/` as `<page>.html` +
   a readable `<page>.txt` (via `extract_pages.py` or an inline parse). Read each `.txt`, and list
   every dated fact / claim to modernise. Give `extract_pages.py` the fortnight's Canvas module, or, when
   one Canvas module holds every fortnight under headings, the fortnight's heading:
   `python3 scripts/extract_pages.py "Module 3 - Weeks 5&6" _work/module-3` or
   `python3 scripts/extract_pages.py "Weeks 5&6" _work/module-3`. Only that fortnight's pages may be in
   `_work/<slug>/`: the equation sweep and review read every page there.
3. **Research + imagery agents, per page (~2 each).** Fan out background agents:
   - a **research agent** verifies each dated fact, gives the current value, and returns a **primary,
     peer-reviewed reference with a real DOI** (or an authoritative source where no paper exists),
     plus a short supporting quote — and flags anything you proposed that is wrong;
   - an **imagery agent** sources a hero + a few figures, returning **verified direct image URLs**
     (prefer Wikimedia Commons originals), licence, credit, and a caption/alt for each.
4. **Crossref-verify every DOI yourself** (`https://api.crossref.org/works/<doi>` returns the title +
   authors). Never trust an unverified DOI; a fabricated citation is the number-one risk.
5. **Author three JSON files per page** (schemas + annotated examples in [templates/](templates/)):
   - `_work/specs/<slug>/<key>.json` — the modernisation spec: `outdated` (tolerant find→fix),
     optional `raw` (exact-HTML edits), `additions` (anchor→new paragraph), `objectives` (3–4),
     `self_checks` (3), and flags (`uk_spelling`, `localise_footnotes`, `unwrap_links`, …).
   - `_work/<slug>/build_<key>.json` — the build config: the `hero` and the `figures` list.
   - `_work/<slug>/refs/<key>.json` — the references (each: `anchor`, `citation` in ApJ style,
     `doi`, `url`).
6. **Build:**
   ```
   python3 scripts/build_page.py <mod> <key>            # mockup preview
   python3 scripts/build_page.py <mod> <key> fullpage   # paste-ready full page
   python3 scripts/attach_refs.py <mod> <key>           # footnotes + References list
   python3 scripts/build_redline.py <mod> <key>         # review-only track-changes view
   python3 scripts/equations.py verify <mod>             # only if the module has equations
   python3 scripts/gate.py <mod>                         # fail-loud mechanical gate (run last)
   ```
   The builders **exit non-zero, write nothing, and name any anchor they could not place uniquely**
   (or any edit they refused as unsafe) — fix the spec/refs and re-run rather than shipping a dropped
   edit. (See "Anchor gotchas" below.) They also print `note:` lines worth reading: what the hero
   replaced, glossary links carried into a fix, spelling left alone in possible names.
   `attach_refs.py` **never writes a page with a missing marker and exits non-zero**, and on a re-run
   it checks an already-referenced page still matches its refs file. `gate.py` re-checks the whole
   page mechanically — see "Known pitfalls (why the gate exists)". On a module with equations, add
   `--allow-unreviewed-equations` to the gate until step 7 records the equation checkers' review
   (`equations.py approve`); then the gate must pass without it.
7. **Multi-agent verification** (the review pass — [prompts/2-verification-review.md](prompts/2-verification-review.md)).
   Fan out adversarial reviewers over the *built* pages: one per page (science incl. retained
   content, internal contradictions, markup, self-checks, note quality, spelling/dashes), one
   **reference-integrity** auditor (does each citation actually support its sentence? markers 1:1 and
   ascending? no fabrication?), one **cross-page fact-consistency** auditor (the same fact stated the
   same way on every page), one **image + external-link-rot** auditor (fetch every new image; flag dead
   links to unwrap), and, if the module has equations, **two independent equation checkers**.
   **Re-verify every finding yourself, apply fixes to the JSON, rebuild, re-verify.** If the module has
   equations, record the checkers' sign-off with `python3 scripts/equations.py approve <mod> --by "<who>"`,
   then run the gate without `--allow-unreviewed-equations`.
8. **(Optional but recommended) Final validation pass** ([prompts/3-final-validation.md](prompts/3-final-validation.md))
   over the finished artifacts before sign-off — a fresh adversarial sweep of correctness, figures,
   references and note quality.
9. **Document + present.** Regenerate `new-images/credits.csv`, write the module's `CHANGES.md`,
   update the README/tracker. Present the redlines + full-page links and **pause for sign-off**
   before the next module.
10. **Paste back into Canvas.** Open the page → **Edit** → `</>` → select-all → paste the
    `full-page/<key>--FULL-PAGE.html` → **Save**. (`pbcopy < file` puts it on your clipboard.) Upload
    any self-hosted copyright image to Canvas Files and swap its `REPLACE_AFTER_UPLOAD` placeholder.
    To undo: the page's ⋮ menu → *View Page History* → restore.

---

## Build commands (reference)

Run from the toolkit folder (the one that holds `scripts/`). Every script finds the project through
`BASE`. `<mod>` is a `MODULES` key; `<key>` is a page slug (the
spec/build/refs filename stem).

| Command | Does |
|---|---|
| `python3 scripts/init_structure.py [--dry]` | Create every module's folders from `MODULES`. |
| `python3 scripts/extract_pages.py "<Canvas module or heading>" _work/<slug>` | Pull one fortnight's page HTML/text from the export: a Canvas module's pages, or those under a heading inside one (up to the next heading at its level, which it names). Refused, with nothing written: a name matching nothing or more than one, two pages with one file name, a title that gives no file name, an empty selection, and an output folder already holding pages outside the selection. |
| `python3 scripts/commons_search.py "<query>"` | Search Wikimedia Commons for licensed images. |
| `python3 scripts/build_page.py <mod> <key>` | Build the **mockup** preview. |
| `python3 scripts/build_page.py <mod> <key> fullpage` | Build the **paste-ready full page**. |
| `python3 scripts/attach_refs.py <mod> [key]` | Add footnote markers + a References list (all or nothing per page; re-runs verify). |
| `python3 scripts/build_redline.py <mod> <key>` | Build the **review-only** redline from the same pipeline as the build (regenerate every build). |
| `python3 scripts/equations.py sweep <mod> [key]` | Find pictures of equations and symbols (and Canvas equations already there), with the automatic checks; print the `equations` list to review and paste into the spec. |
| `python3 scripts/equations.py verify <mod> [key] [--refresh]` | Ask Canvas's renderer to draw every equation on the built full pages; results cached in `_work/equations_verified.json`. |
| `python3 scripts/equations.py review <mod> [key]` | Write `_work/<slug>/equations-review.md`, the worksheet for the two equation checkers, and the module's **equations sheet** (`<deliver>/changes-highlighted/equations.html`). |
| `python3 scripts/equations.py approve <mod> [key] --by "<who>" [--notes notes.json]` | Record the checked equations as reviewed (`_work/equations_reviewed.json`; the gate requires it), with the checkers' notes; updates the sheet. |
| `python3 scripts/equations.py fixsheet <course-data.js> --out <folder> [--host <canvas host>] [--no-verify]` | **No project needed:** a fix sheet for fixing a whole course's equations by hand in Canvas (prompt 4). |
| `python3 scripts/equations.py check-pasted <folder> [file\|folder] [--host <canvas host>]` | Check pages copied back out of Canvas after fixing them against the fix sheet (`--host`: for this check only). |
| `python3 scripts/gate.py [<mod>\|path] [--cid N] [--allow-digit-endash] [--allow-unverified-equations] [--allow-unreviewed-equations]` | **Fail-loud mechanical gate** over the built pages — run before pasting. |
| `python3 scripts/progress.py [<mod>] [--json] [--allow-digit-endash] [--allow-unverified-equations] [--allow-unreviewed-equations]` | **Where-are-we status** derived from disk (every drop-zone page, AUTHORED/BUILT/DONE + next unfinished). The `--allow-*` flags match the gate's. |
| `python3 -m unittest discover -s tests` | Run the engine's tests (after changing any script). |
| `python3 scripts/fetch_images.py <mod>` | Download + optimise local image backups (optional). |

The engine core (`build_lib.py`) is course-agnostic; per page you author only the three JSON files.

---

## The three JSON files (per page)

Full annotated examples: [templates/spec.example.json](templates/spec.example.json),
[templates/build.example.json](templates/build.example.json),
[templates/refs.example.json](templates/refs.example.json). In brief:

**spec** (`_work/specs/<slug>/<key>.json`) — the modernisation:
- `outdated`: `[{quote, fix, drop_links?, drop_formatting?, drop_images?}]` — replace a dated sentence. `quote` is matched
  **tolerantly** (tags, whitespace, entities and quotes are normalised), so use readable text. A
  glossary/other link inside the quote is carried into the fix automatically when the fix mentions its
  word as often as the quote does (the same mention keeps the link); otherwise the
  build refuses and prints the link HTML to paste in (or set `drop_links: true`). Empty anchors and
  buttons are kept; quotes that cross a paragraph/list boundary, cut formatting in half, or contain a
  footnote marker or an image link are refused. A superscript/subscript in the quote (`10<sup>8</sup>`,
  `CO<sub>2</sub>`) must be written into the fix as HTML, or the edit is refused (losing it turns
  10⁸ into "108"); bold/italic the fix drops is reported by word. `drop_formatting: true` accepts the loss.
  A quote that spans an image (an equation, say) is refused unless the fix keeps as many images (write
  an equation as `[[eq: LaTeX]]`); `drop_images: true` drops them on purpose.
- `raw`: `[{find, replace, only?}]` — an **exact-HTML** replace, for subscript/markup the tolerant
  matcher handles awkwardly (e.g. `M<sub>Jup</sub>`). `only:"fullpage"|"mockup"` if the two sources
  differ.
- `additions`: `[{anchor, what}]` — insert a new `<p>` after the paragraph containing `anchor`.
  **Anchor to `<p>` body text**, never inside a `<li>`, `<figcaption>` or `<sup>`.
- `remove_li`: `["anchor"]` — delete the whole list item containing the anchor (e.g. a bad reference).
- `equations`: `[{img, latex, expect?}]` — replace the image whose tag contains `img` (e.g. `tex/13f64252`,
  or `files/16956806` for a picture kept in the course files) with a Canvas equation image of `latex`;
  `img` must match exactly `expect` images (default 1). For a picture of a single symbol, give `text`
  instead of `latex` (`{"img": "tex/f6d69be4", "text": "~"}`): it is typed as text. Only listed images
  are converted; `equations.py sweep` drafts the list. See "Equations" below.
- `[[eq: LaTeX]]` anywhere in `fix`, `what`, `replace`, `objectives` or a self-check writes a new
  equation there. In JSON write every backslash twice (`"[[eq: \\frac{1}{2}]]"`).
- `objectives`: three or four verb-first outcomes. `self_checks`: three `{q, a}` on core concepts;
  `selfcheck_before: "Heading"` places them before that heading instead of the last "Summary".
- flags: `uk_spelling`, `localise_footnotes`, `unwrap_lexicon:[…]`, `unwrap_links:[…]`.

**build** (`_work/<slug>/build_<key>.json`) — `live` (the `_live-html` basename), `hero`
(`module, section, title, hook, url, credit, bg_pos`, optional `keep_top_figure`), optional
`hero_mode`, and `figures` (each: `mode` [`after`|`replace_figure`|`replace_img`|`replace_after_heading`],
`anchor`/`old_marker`/`old_src`, optional `is_heading`/`nth`, `hotlinkable`, `filename`, `url`, `alt`,
`caption`, `credit`).

**The hero** replaces the page's opening title heading and the figure directly under it (the build
prints which figure it removed; set `"keep_top_figure": true` in the hero to keep that figure under the
banner). A title heading with no figure is replaced on its own, but only if it has `id="1"`/`"index"`
or reads exactly as the hero title, so a real first section heading is never lost; otherwise the hero
goes above the page. The replaced heading's `id` moves onto the hero. Because the full page is built
from live HTML but reviewed via the export-built mockup/redline, the full-page build **stops if the two
would place the hero differently**; pin the intended result with `"hero_mode"` (`"title+figure"`,
`"title"` or `"prepend"`) once you have checked it.

**refs** (`_work/<slug>/refs/<key>.json`) — `refs: [{fact_id, anchor, url, citation, doi, is_paper}]`.
`anchor` is a short phrase in the final text where the `[n]` marker attaches; `citation` is ApJ style
(`Surname, F. I., et al. YYYY, Journal, Volume, Page`). Optional: `label` (plain text used when there
is no `citation`), `include: false` (keep the entry but don't attach it), `resolves: false` (its URL
failed a link check; dropped unless it is a jpl.nasa.gov page, which blocks automated checks).

The exact HTML/colours the engine emits for the hero, box, self-checks, figures and references are in
[templates/features.html](templates/features.html) (for reference; the engine writes them for you).

---

## Image policy (governs every image decision)

A Canvas course sits behind a student login, so under an educational statutory licence you may use
the **best teaching image regardless of licence**, provided it is attributed. Delivery depends only
on the licence:

| Licence | Delivery | `hotlinkable` |
|---|---|---|
| Public domain / Creative Commons | **Hotlink** the stable URL (prefer Wikimedia originals). | `true` |
| Copyright / all rights reserved | **Self-host**: download to `new-images/`; the full-page emits a `REPLACE_AFTER_UPLOAD` placeholder — you upload to Canvas Files and swap the `src`. **Never hotlink copyright.** | `false` |

Heroes are CSS background images, so a hero **must** be PD/CC. Record every image in
`new-images/credits.csv`. Optimise before self-hosting (≤1400 px longest side, JPEG q~85;
macOS: `sips -Z 1400 -s format jpeg -s formatOptions 85 file.jpg`).

---

## Equations

Canvas draws an equation from its URL: `/equation_images/<the LaTeX, URL-encoded twice>?scale=1` is a
renderer, not a stored file, and needs no login. So an equation is written offline exactly as the Canvas
editor writes it (`<img class="equation_image" ... data-equation-content="LaTeX" ...>`), and checked by
fetching that URL.

1. **Find the pictures of equations.** `python3 scripts/equations.py sweep <mod>` lists, per page:
   - pictures of equations on the old SAO CMS (`teximage`), whose files no longer load;
   - pictures of equations kept in the course files, which still display but carry raw LaTeX as alt text
     (named `files/<id>`, which matches both the export and the live page);
   - pictures of a single symbol (`~`, `|`, `[`, `]`: the old CMS's Textile treated these as markup, so
     they were drawn). House style types them as text, so the sweep drafts `"text"` for them.

   For each it gives the LaTeX read from the alt text and the words around it, and it prints an
   `equations` list for the spec. Where an alt cannot be used as it stands, the entry carries a `_check`:
   - the old CMS turned `+...+`, `^...^` and similar into tags: a suggested repair is given; confirm it;
   - the old CMS **cut the alt off** at the quote of a tag it wrote: there is nothing to repair, so the
     `_check` names the picture file to read the equation from.

   Images that are only *shaped* like an equation (short and wide) are listed for review, never converted.
2. **Read the automatic checks** printed under each item (`check: ...`), and fix the LaTeX where they are
   right:
   - a superscript or subscript hanging off an arrow or operator (`\rightarrow ^{4}He`: write `{}^{4}He`);
   - a superscript on a number before an element (`6 ^{1}H` reads as 6¹; write `6\,{}^{1}H`);
   - a number running into its unit (`1 {\rm AU}` renders "1AU"; write `1\,{\rm AU}`);
   - a reaction that does not balance (mass number and charge for nuclear reactions, each element for
     chemical ones). This check makes no claim about notation it cannot parse.
3. **Review and paste** the list into the page's spec. Nothing is converted without an entry.
4. **Build** as usual. The redline shows each conversion inline (the old image's alt struck through,
   the new equation or symbol beside it).
5. **Verify** after the full-page build: `python3 scripts/equations.py verify <mod>`. Each distinct
   LaTeX string is fetched once from `https://<CANVAS_HOST>/equation_images/...` and the result kept in
   `_work/equations_verified.json` (HTTP 422 is a LaTeX syntax error; an SVG carrying a MathJax error is
   one MathJax caught). The build refuses LaTeX already known to fail.
6. **Check the equations with two agents, then record it.** `python3 scripts/equations.py review <mod>`
   writes the worksheet. Two independent equation checkers (prompts/2-verification-review.md) work
   through it, checking:
   - the transcription, against the old picture;
   - the physics, chemistry and arithmetic;
   - agreement with the surrounding text;
   - how it reads once rendered.

   The same command writes the module's **equations sheet** (`<deliver>/changes-highlighted/equations.html`):
   every equation and typed symbol, with these, numbered as on the worksheet:
   - the old picture (or its alt) beside what Canvas draws;
   - the words around it;
   - the automatic checks;
   - whether it is verified and reviewed.

   Each converted image on the difference pages links to it, and a &#9888; beside it marks an automatic
   check on its LaTeX.
   Fix what they find, rebuild and verify, then `python3 scripts/equations.py approve <mod> --by "<who>"`
   records the sign-off in `_work/equations_reviewed.json`.
7. **Gate.** It fails a page that has any of these:
   - an unconverted picture of an equation;
   - an inconsistent equation tag (alt, title, `src` and `data-equation-content` must agree);
   - an equation that failed, is not yet verified, or **nobody has reviewed**.

   The automatic checks are listed as warnings. `--allow-unverified-equations` (offline work) and
   `--allow-unreviewed-equations` (drafts) downgrade those two to warnings; never ship with either.

`approve --notes notes.json` (`{"LaTeX": "the checkers' finding"}`) keeps each reconciled finding with
its record, and the sheet shows it.

New equations go in spec text as `[[eq: LaTeX]]`; the checkers review those too. Display equations
become equation images; inline symbols in running prose stay as text with `<sub>`/`<sup>` (house-style.md).
**An equation that stands alone on its line is centred.** Its paragraph gets `style="text-align: center;"`, as
Canvas's *Align Center* writes it, and an existing `text-align` is left alone. This applies to a converted
picture and to an addition that is only an equation. An equation inside a sentence stays inline. On the quick-fix
sheet, such a card says to centre the line (method A), and its Copy HTML is the whole line, centred (method B).

---

## Fixing a course's equations by hand (no project)

When a course's equations need fixing but the course is not being fully modernised (pictures on the
retired SAO CMS, say), the export alone is enough. **Don't paste whole pages rebuilt from an export back
into Canvas:**
- the export rewrites image and file links to its own copies;
- pages can point at other courses;
- the export may be out of date.

Replace only the equations, by hand:

1. `python3 scripts/equations.py fixsheet <path/to/viewer/course-data.js> --out <folder>` writes:
   - `index.html`, the fix sheet: one card per picture, with symbols grouped by paragraph. Each card shows
     the old picture beside what Canvas will draw, the LaTeX and the HTML with copy buttons, the automatic
     checks, any sentence edit, the equation checkers' verdict, and a tick-box (kept in the browser);
   - `pages/<page>/today|after|changes.html`;
   - `worksheet.md`, for the checkers;
   - `decisions.json`.

   **The Canvas host.** Swinburne's Canvas (`CANVAS_HOST` in `scripts/build_lib.py`) draws and verifies
   the equations, and a page copied out of Canvas names it in every equation's address; the first line
   fixsheet prints names it. Nothing needs setting. Should the host ever change, give fixsheet
   `--host <canvas host>` once (a whole address copied from the browser works too): the sheet keeps it in
   `decisions.json`, and reruns and `check-pasted` use it.
2. **Every decision lives in `decisions.json`.** The first run drafts it from the old alt text, and
   reruns keep your edits. If an edit leaves it unusable (not valid JSON, a key given twice, or an
   entry of the wrong kind), fixsheet and check-pasted stop and name the line or the entry, and the file
   is left as it is:
   - `"pictures"` holds `{"<locator>": {"latex": ...}}` or `{"text": "~"}`, with optional `"why"`,
     `"skip": true`, `"confirmed": true` and `"content": true` or `false` (does what the equation says
     change? See step 4). A picture is keyed by its locator because the same picture is the same
     equation on every page;
   - `"sentences"` holds `{"page", "find", "replace", "near", "label"}`:
     - `page` is the title, or the page's slug when two pages share a title;
     - `find` is plain words, with no markup, occurring once on the page;
   - `"verdicts"` is keyed by the worksheet's item keys: `OK`, `FIXED`, `FIX`, `DECIDE` or `NOTE`;
   - `"host"` is the Canvas host, present only when fixsheet was given `--host` (see step 1).
3. **Cards marked "Needs you"** have something for a person to do:
   - no LaTeX yet (the old CMS cut the alt off, so the card names the picture file to read it from);
   - a suggested repair to confirm;
   - LaTeX or text that the toolkit refuses.
4. **A picture that still displays is optional.**
   - It becomes "Fix: the equation changes" only when what the equation says changes. That means the
     LaTeX differs from the old alt beyond spacing, fonts, and braces that group nothing (empty, or around
     a single symbol), or the entry says `"content": true`. Give an owner-decided change `"content": true`
     anyway: the test errs towards "changes", but it is a test.
   - A rendering-only correction leaves it optional.
   - A sentence edit beside it makes the sentence a fix; converting the picture stays optional.
5. **The exit code:**
   - **1** while anything needs you, Canvas cannot draw an equation, an equation could not be verified
     (unless `--no-verify`), or a sentence edit is not usable.
   - **The summary line** also counts the cards without a checkers' verdict, and those still FIX or
     DECIDE. Hand the sheet over only when both counts are 0.
6. **After fixing a page in Canvas,** copy its HTML out (Edit, then `</>`) into
   `<folder>/pasted/<page>.html` and run `python3 scripts/equations.py check-pasted <folder>`. It confirms
   the page against the sheet:
   - no old picture left (an optional one may stay);
   - every equation present and consistent;
   - every typed symbol in its sentence;
   - every sentence edit made.

   If the pasted equations name a host other than the sheet's, it says so and gives the
   `fixsheet --host` to rerun with (`check-pasted --host` overrides it for one check).

Prompt 4 (`prompts/4-equation-fix-sheet.md`) runs the whole loop, including the two equation checkers.

---

## Anchor gotchas (hard-won)

- **Author anchors from the actual HTML with tags stripped to nothing**, not from a `.txt` digest.
  A digest inserts a space where each tag was, so `Ceres</a>,` becomes `Ceres ,` in the txt but
  normalises to `Ceres,` — an anchor with the extra space won't match.
- **Subscript sentences** (`M<sub>Jup</sub>` normalises to `MJup`, not `M Jup`) need a `raw`
  exact-HTML edit or a normalised no-space quote.
- **A tolerant `outdated` that spans into a `<ul>`** (or across paragraphs) is refused — use `raw` for
  whole-list replacements.
- **Additions insert past the enclosing `</p>` only** — anchor to `<p>` body text, never inside a
  `<li>`/`<figcaption>`/`<sup>`, and never to a phrase a later edit changes.
- **A ref/figure anchor whose phrase also appears in a figure caption collides (cnt=2)** — anchor to
  a phrase unique to the body.
- **`uk_spelling` and dash removal run at finalise**, so a **reference anchor** containing a word the
  spelling map changes (e.g. `sulfide`→`sulphide`) must use the British form, and one containing a
  dash must use what the dash became (a hyphen in `Hertzsprung-Russell`, " to " in a range; a typed
  `-` matches a minus sign); figure anchors (applied earlier) keep the original.
- **Figures sharing one paragraph render in reverse of the build-config order** (the last-processed
  lands first) — to show A before B, list B before A.
- The builder reports every unplaced anchor with its count — **fix, don't ship**.

---

## Directory layout of a project you build

```
<BASE>/                          (your project; init_structure.py builds this. scripts/ stays in the
                                  toolkit folder, beside the project or around it)
├── _live-html/<slug>/           you paste each page's LIVE Canvas HTML here (+ _PASTE-HERE.md)
├── _work/<slug>/                extracted <page>.html/.txt, build_<key>.json, refs/, images/
├── _work/specs/<slug>/          the per-page modernisation spec JSONs
└── Module-N-<Topic>/            one folder per fortnight/section
    ├── full-page/               *** THE PASTE-READY PAGES ***  <key>--FULL-PAGE.html
    ├── mockups/                 browser previews  <key>--MIDDLE-GROUND.html
    ├── changes-highlighted/     redline review views  <key>--CHANGES.html  (regenerate every build)
    ├── new-images/              credits.csv (+ optimised local backups)
    ├── snippets/                optional surgical paste-blocks
    └── CHANGES.md               per-page change summary for the module
```

---

## Per-page done checklist

- [ ] Live HTML pasted to `_live-html/`; course-id check passes (all live id, or built-from-live)
- [ ] Every dated fact reviewed and **verified** against a fetched source; corrections applied
- [ ] All original content kept; modern facts woven in invisibly; British spelling; no em/en dashes
- [ ] Hero + "What you'll be able to do" (3–4) + three core-concept self-checks (`<strong>` bold)
- [ ] New images licence-cleared, real alt text, logged in `credits.csv`; heroes PD/CC
- [ ] Every new fact carries a footnote to a **fetched-and-quoted** source; **every DOI Crossref-checked**;
      unverifiable claims softened/dropped; References list merged at page foot
- [ ] Full-page built from live HTML, 0 leftover export refs; markers ascend; mockup renders; links resolve
- [ ] Multi-agent verification passed; findings re-verified and fixed; rebuilt
- [ ] **`python3 scripts/gate.py <mod>` passes (0 ship-blockers)**; any warns understood
- [ ] Redline regenerated (`changes-highlighted/`); `CHANGES.md` + tracker updated
- [ ] Pasted + saved in Canvas; any copyright image uploaded and its placeholder swapped

---

## Known pitfalls (why the gate exists)

These are the defect classes that actually slipped through on real courses despite careful review.
`scripts/gate.py` now catches each one mechanically; run it before every paste (`gate.py <mod>`, exit
1 = ship-blocker). It reports FAILs (block) and warns (look). The classes:

- **Half-updated contradictions across pages** — a fact modernised on one page, stale on another
  (a moon count reading 79 on one page and 95 on another). The single worst class, and *no per-page
  reviewer catches it*: prompt 2 now runs a dedicated **cross-page fact-consistency auditor**, and you
  should pick one canonical value per fact and sweep every page.
- **Dropped footnote markers (latent)** — rewording a sentence orphans a `refs/*.json` anchor. After any
  reword, **rebuild marker-free then re-attach**. `attach_refs` never writes a page with an unplaced
  marker (so every re-run fails until it is fixed), re-checks an already-referenced page against its
  refs file, and the gate re-checks the marker↔References bijection (honouring `<ol start="N">` for
  continued numbering) and fails a page whose refs were never attached. A repeated marker number (one
  source cited twice) is fine.
- **Em/en dashes** — including "5–10" ranges, and entity spellings (`&ndash;`, `&#8212;`). The engine's
  `strip_dashes` keeps URLs intact (percent-encoded), turns ranges into " to " (also `10³–10⁴`,
  `0.8 AU–1.1 AU`), a dash before a number or in a short superscript into a minus sign (`–145 °C`,
  `O²⁻`), an unspaced en dash in a compound into a hyphen (`Hertzsprung-Russell`), drops a dash that
  opens a line, and turns any other dash into a comma; `build_page` *asserts* none survive, and the
  gate re-checks the output (counting entity spellings too).
  If a unit *keeps* digit-range en-dashes as a house-style choice, run the gate with
  `--allow-digit-endash` — it then flags only genuine non-range dashes (unit/superscript ranges like
  `0.8 AU–1.1 AU` or `10³–10⁴` are recognised as ranges, not defects).
- **Stale course-ids** — an export-built page can carry the source course's file ids, so students see
  broken images. Build from **live** HTML; the gate flags any id that differs from the course majority.
- **Broken equations** — bitmap equations hosted on the retired SAO CMS (`.../cms/sao/files/tex/...png`)
  no longer load, so students see a broken image with LaTeX for alt text. Convert them ("Equations"
  above); the gate names each one left. A single backslash in spec JSON silently corrupts LaTeX
  (`"\frac"` is a form feed), so the build refuses LaTeX containing control characters.
- **Equations that render but are wrong** — a transcription slip, a prescript that hangs off an arrow, a
  number running into its unit, a reaction that no longer balances. Canvas draws all of these happily.
  The automatic checks catch the mechanical ones; the two equation checkers catch the rest, and the gate
  refuses any equation whose review was not recorded (`equations.py approve`).
- **Alt-text defects** — empty `alt=""` on an informative image, a raw-LaTeX `alt` on an equation
  image, a filename-as-alt, or `data-decorative="true"` sitting on an image that has real alt text.
  The gate flags all four; `build_page` auto-drops `data-decorative` from any image that has real alt
  text (`fix_decorative_alt`). (Retained book images are *not* decorative by default — describe them.)
- **Mixed-content `http://` image srcs** — Canvas blocks them; the gate fails on any, and `build_page`
  now auto-upgrades image srcs to `https://` at finalise (`secure_img_srcs`).
- **Split-page reference sets** — if you slice a long page into "Part N of M" children, the References
  list is usually consolidated on the last child while markers link out to DOIs across all parts. The
  gate recognises a "Part N of M" breadcrumb and downgrades the per-page marker↔list check to a warn
  for those pages (it would otherwise mistake the intentional split for a dropped marker).
- **Dead-tech / slide relics** — Flash/QuickTime links, `.swf`, `[MP4, size]` labels, `#ffcc99`
  highlight spans, "on the next slide" prompts, a `Hero:` prefix left on a caption, editorial leaks.
- **Markup breaks** — unbalanced `<figure>/<figcaption>/<details>/<ol>`, a figure nested in a
  `<figcaption>`, duplicate element `id`s (break Canvas in-page anchors). The gate checks tag balance
  and duplicate ids; `build_page` auto-uniquifies duplicate ids (`dedupe_ids`) and strips leftover
  `#ffcc99` slide-highlight spans (`strip_highlight`) at finalise.
- **Duplicated passages** — the same fact pasted three times across a screen; the gate warns on a
  long paragraph repeated verbatim on a page.
- **Fabricated / mismatched references** — the number-one credibility risk; not fully machine-checkable.
  Kept in check by the fetch-and-quote rule, Crossref DOI verification, and the reference-integrity
  agent (does each `[n]` actually support its sentence?). The gate only checks marker mechanics.

---

## The prompts

- [prompts/0-setup-kickoff.md](prompts/0-setup-kickoff.md) — paste to a fresh assistant to inspect the
  export, agree the mapping, wire the constants, create folders, and pause for sign-off.
- [prompts/1-build-a-module.md](prompts/1-build-a-module.md) — the per-module research → build loop.
- [prompts/2-verification-review.md](prompts/2-verification-review.md) — the multi-agent review pass.
- [prompts/3-final-validation.md](prompts/3-final-validation.md) — the final adversarial sweep before sign-off.
- [prompts/4-equation-fix-sheet.md](prompts/4-equation-fix-sheet.md) — fix a course's equations by hand from its
  export alone (no project): fix sheet, equation checkers, after-paste check.
- [prompts/resume.md](prompts/resume.md) — paste to a **fresh session** to resume an interrupted run.

Start at prompt 0.

## Pausing and resuming (surviving session / usage limits)

A run is naturally chunked with a **sign-off pause between modules** (prompt 1), and one page is the
atomic unit of work — so the safe rhythm is: after each page is built + gate-clean + verified, the
assistant shows a short status and **asks "happy to proceed?"** before the next page. That interactive
checkpoint is also the clean place to stop if a limit is near. On a module with equations, a page is
gate-clean with `--allow-unreviewed-equations` until the module's equations are approved (prompt 1,
step 7); after that, without it.

Nothing is lost across a restart because state is **derived from the artefacts on disk**, not held in
memory:
- **`python3 scripts/progress.py`** prints, per module, which pages are AUTHORED / BUILT / gate-clean
  and names the **next unfinished page** — self-truthing (it reads the files), so it can't drift.
- **`RESUME.md`** (from `templates/RESUME.template.md`, created at setup) is the human-readable journal:
  one line per checkpoint plus any open questions / pending sign-offs.
- To resume in a new session, paste **[prompts/resume.md](prompts/resume.md)** — it reads both, reports
  where things stand, and continues from the next unfinished page after you confirm.

Because every build script is idempotent, re-running anything is always safe; a half-finished page is
simply rebuilt. `progress.py` lists every file in the drop-zone, so a page nobody has started yet (or
whose live HTML is still an empty placeholder: "AWAITING PASTE") shows up, and a page only counts as
DONE once it is built, its references are attached and the gate is clean.

---

## Testing the engine

`python3 -m unittest discover -s tests` (standard library only, a few seconds). The tests cover each
defect class the engine guards against (dashes, spelling, unsafe edits, the hero, references, progress,
the redline, equations) and run the full command-line pipeline on two fixture pages in `tests/fixtures/`, comparing
every output with the reviewed snapshot in `tests/goldens/fixed/`. `tests/goldens/original/` holds what
the first release of the toolkit produced for the same pages, for comparison; `CHANGELOG.md` explains
every difference. Run the tests after changing any script; if you change behaviour on purpose, review
the difference and refresh the snapshot with `python3 tests/harness.py scripts tests/goldens/fixed`.

`python3 tests/realdata_equations.py <path/to/viewer/course-data.js> [--verify]` is a separate check of
the equations feature on a whole course export (it reads the export only): it reports every picture of
an equation or symbol, the automatic checks, and the gate's equation verdict on converted copies;
`--verify` also asks Canvas's renderer to draw every equation.
