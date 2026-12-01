# Changelog

## 1.2 — Canvas equation images (2026-12-01)

Changes since 1.1 (released on its own and left unchanged). Prompted by a comparison with another
course's build pipeline, and urgent for the first real course it was tested on: all 20 of its equations
are `teximage` pictures on the retired SAO CMS, which now returns 404, so every equation in the course shows as a broken image.

### Added: equations
- **Canvas equation images from LaTeX.** `eq_tag()` writes exactly what the Canvas editor writes:
  `<img class="equation_image" ... src="/equation_images/<LaTeX URL-encoded twice>?scale=1"
  alt="LaTeX: ..." data-equation-content="...">`. Canvas renders that URL on request (no login). The
  paste-ready page uses the relative URL; the mockup and redline use the absolute one so previews render.
- **Converting bitmap equations from an explicit list.** A spec's `equations` list (`{img, latex,
  expect?}`) replaces each named image with an equation image. Nothing is converted without an entry.
- **New equations in spec text:** `[[eq: LaTeX]]` in `fix`, `what`, `replace`, objectives or self-checks.
  One left anywhere else (a hero hook, say) stops the build, and the gate fails it.
- **`scripts/equations.py sweep`** lists each page's bitmap equations with the LaTeX from their alt text and
  the words around them, and prints the `equations` list to review and paste. An alt the old CMS mangled
  (`+...+` turned into `<ins>...</ins>`) gets a suggested repair and a `_check` note. Images only shaped
  like an equation (short and wide, e.g. a banner) are listed for review, never converted.
- **`scripts/equations.py verify`** asks Canvas's renderer to draw every equation on the built full
  pages (HTTP 422 or a MathJax error means the LaTeX is broken) and caches the results in
  `_work/equations_verified.json`, one fetch per LaTeX string.
- **LaTeX is cleaned and checked** (`clean_latex`): legacy entities and their Unicode forms map to LaTeX
  (so the export and the live page agree), `$...$` delimiters go, and LaTeX with non-ASCII, leftover
  markup, two `$` groups or unbalanced braces is refused with the reason. **A single backslash in spec
  JSON** (`"\frac"` is a form feed in JSON) is refused with "write every backslash twice".

### Added: checks
- **Gate:** a Canvas equation image must be consistent (alt, title, decoded `src` and
  `data-equation-content` agree, on `CANVAS_HOST`) and verified; one that failed, or is not yet
  verified, fails the page (`--allow-unverified-equations` downgrades unverified to a warning, for
  offline work only). A leftover bitmap equation fails as "bitmap equation <name>: convert it", where
  1.1 reported the mangled one as "img with NO alt attribute". Markup inside an image attribute fails.
- **Build:** LaTeX the cache records as failing stops the build. In full-page mode the page's equations
  must match those of the export-built page (which the mockup and redline show), or the build stops.
- **Edits:** an `outdated` quote that spans an image (an equation, say) is refused unless the fix keeps as
  many images; `drop_images: true` drops them on purpose. `drop_links` alone no longer drops an image link.
- **Redline:** a conversion is shown inline (the old image's alt struck through, the equation beside it),
  so paragraphs stay intact; an equation added inside a fix is highlighted; the legend counts conversions.

### Fixed
- **Tags with `>` inside an attribute** (the mangled equation alts) were cut short. The matcher, the
  figure styling and the gate now read whole tags, honouring quoted attribute values, so the alt no
  longer leaked into anchor text. Only quotes that open an attribute value count, so an apostrophe in an
  HTML comment cannot swallow the page.
- `finalise_figures` no longer adds rounded corners to equation images.

### Tested
- 127 tests (54 new), all offline: encoding against Canvas's own form, cleaning (all 20 real alts from
  the first course), detection, conversion, placeholders, the gate, the build guards, the redline, the sweep, and
  verification with an injected renderer. The Jupiter fixture gained three real equations (including the
  mangled one) and one `[[eq: ...]]`; both snapshots were regenerated after review (the Europa outputs
  are byte-identical).
- On the first course's real export (`tests/realdata_equations.py`): 20 bitmap equations found (19 ready, 1 with
  a suggested repair); all 20 converted; the 17 distinct LaTeX strings all render in Canvas;
  the gate then reports no equation failures. (The result files were kept outside the release.)

### Finished (2026-12-01): every picture of an equation, checks that catch mistakes, a recorded review
Prompted by a second real course. The first round's sweep found only the
retired CMS's pictures, and nothing checked that an equation was *right*. Version 1.2 was still
unreleased, so this round finishes it in place; the earlier state is not kept as a separate version.
- **Pictures kept in the course files are found.** Any image whose alt is LaTeX is now a picture of an
  equation, wherever it is stored. The second course has 12; they display, but their alt text is raw LaTeX.
  - `img_locator` names a course file `files/<id>` from `data-api-endpoint`, so one `equations` entry
    matches both the export (`viewer/files/...`) and the live page (`/courses/N/files/<id>/...`).
- **One-symbol pictures are typed as text.** The old CMS drew `~`, `|`, `[` and `]` as pictures, because
  its Textile filter treats them as markup. The second course has 16.
  - The sweep drafts `{"img": ..., "text": "~"}` for these, and the build types the character.
  - Symbols outside ASCII are written as entities.
  - The redline shows "OLD IMAGE → ~".
- **Damaged alt text:**
  - `suggest_latex` now repairs every Textile mark still intact: `<ins>`, `<sup>`, `<sub>`, `<del>`,
    `<em>`, `<strong>` and caps spans.
  - An alt cut off at the quote of a tag the CMS wrote into it (two in the second course) gets no guess. Its
    `_check` names the picture file to read the equation from.
- **Automatic checks** (`lint_latex`): the sweep prints them, the build notes them, `verify` lists them,
  and the gate warns.
  - A script hanging off an arrow or operator (`\rightarrow ^{4}He` puts the 4 on the arrow).
  - A superscript on a number before an element (`6 ^{1}H` reads as 6¹).
  - A number running into its unit (`1 {\rm AU}` renders "1AU").
  - A reaction that does not balance (`check_reaction`): mass number and charge for nuclear reactions,
    each element for chemical ones, every step of a chain. It makes no claim about notation it cannot
    parse.
  - On the two courses they flag exactly the three known problems in the first course, and nothing else.
- **A recorded review, required by the gate.**
  - `equations.py review` writes the worksheet. For every converted picture, typed symbol and other
    equation it shows the old picture and alt, the LaTeX, the render URL, the verification status and
    the checks.
  - Two independent equation checkers work through it (new section in `prompts/2-verification-review.md`).
  - `equations.py approve --by` records their sign-off in `_work/equations_reviewed.json`, and only for
    verified equations.
  - The gate fails an unreviewed equation. `--allow-unreviewed-equations` makes that a warning, for drafts
    only; `progress.py` passes the flag through.
- **Tests:** 150 tests (23 new in `test_equation_checks.py`), on real cases from both courses:
  - every reaction in both courses balances;
  - a deliberately broken copy of each is caught;
  - the known mistakes are flagged;
  - correct notation stays quiet.

  The Jupiter fixture gained a one-symbol picture and a picture kept in the course files; both snapshots
  were regenerated after review (Europa byte-identical).
- **Real data** (`tests/realdata_equations.py` now takes any export):
  - **The first course:** 20 pictures, 7 check warnings (the known three problems), all 17 LaTeX strings render,
    no equation failures.
  - **The second course:**
    - 16 symbols and 2 equations broken, 12 pictures kept in Canvas, 0 check warnings;
    - all 12 LaTeX strings render;
    - only the 2 cut-off pictures remain until their LaTeX is written.

  The result files were kept outside the release.

### Sheets (2026-12-01): every equation on one page, and fixing a course by hand
The two courses were fixed by hand from sheets made with one-off scripts. This round makes those sheets
part of the toolkit.
- **`scripts/equation_sheet.py`** is one renderer for two sheets: the old picture (or its alt) beside what
  Canvas draws, the words around it, the LaTeX and HTML, notes, the automatic checks, the review and the
  checkers' verdicts. Every item has a stable key (`<page>/<locator>`), used for its anchor, its tick and
  its verdict.
- **The module equations sheet.** `equations.py review` also writes
  `<deliver>/changes-highlighted/equations.html`, numbered like the checkers' worksheet. The worksheet now
  shows each item's key.
  - `approve --notes notes.json` keeps the checkers' reconciled finding with each review record, and the
    sheet shows it.
- **Difference pages:** each converted image links to its card on the sheet, and a ⚠ (with the warning
  as its tooltip) marks LaTeX that raised an automatic check. The link styles are added only to pages with
  equations, so other difference pages are byte-identical.
- **Quick-fix mode** (no project): `equations.py fixsheet <course-data.js> --out <folder>` (new
  `scripts/equation_fix.py`). It writes:
  - the fix sheet, with copy buttons, tick-boxes, "hide optional", symbols grouped by paragraph, sentence
    edits and verdicts;
  - today, after and changes views of each page;
  - the checkers' worksheet, and a verification cache;
  - `decisions.json`: drafted on the first run, kept on reruns. Pictures are keyed by locator, with
    `latex`/`text`, `why`, `skip` and `confirmed`, plus `sentences` and `verdicts`.

  Unresolved items show as "Needs you". A picture that still displays is optional unless its equation
  changes or a sentence beside it does.
- **`equations.py check-pasted <folder>`** checks pages copied back out of Canvas after fixing them. It
  reports old pictures still there, equations missing or inconsistent, and sentence edits not made, and
  the sheet then shows the result on each page.
- **New `prompts/4-equation-fix-sheet.md`** runs the whole loop: draft, resolve, two checkers, reconcile,
  owner decisions, hand-over, after-paste check.
- **Fixes after an independent review of the first toolkit-made sheets** (the review was kept outside the release):
  - **The check after fixing:**
    - it now catches symbols deleted but not typed: each symbol's paragraph must read as the sheet has it;
    - it no longer fails an optional picture left beside a sentence edit.
  - **Rendering vs content:** a rendering-only correction no longer turns a working picture into "Fix:
    the equation changes". Content changes are found by comparing the LaTeX with spacing, braces and
    fonts set aside; `"content"` overrides.
  - **The sheet:**
    - it explains the check after fixing;
    - it lists the cards whose equation changes or that carry sentence edits, and tags those cards
      "+ N text edits";
    - it says where each equation is ("Equation k of n");
    - symbol cards name their picture codes and explain the 1-px pictures.
  - **The run:** it exits 1 when equations could not be verified, and its summary counts the cards still
    without a verdict, or still FIX or DECIDE.
  - **Sentence edits:**
    - one can name its page by slug when two pages share a title;
    - one with markup in `find` is refused.
  - **Smaller fixes:**
    - "words around" lines no longer leak HTML;
    - page views keep links to course files;
    - the worksheet shows checked items as reviewed (OK, FIXED or NOTE).
  - **After the reviewer's re-check:**
    - braces that group several tokens now count as content (`\sqrt{2GM/R}` is not `\sqrt{2GM}/R`);
    - a sentence edit on a page with no pictures of equations gets its own card instead of vanishing;
    - a missing typed symbol is named, with the words before it;
    - the box on checking after fixing says to paste into a plain-text file;
    - prompt 4 asks for `"content": true` on an owner-decided change.
  - **After the final check:**
    - a command followed by a letter stays separate (`\sqrt{\nu x}` is not `\sqrt{\nu}x`);
    - in the after-fix check, each symbol's window comes from the paragraph as it should read, with
      neighbouring symbols optional, so a symbol beside markup (`|E<sub>grav</sub>|`) is found, and one
      missing symbol is reported on its own;
    - sentence-only cards ask for no checkers' verdict.
- **Tests:** 174 tests (24 new in `test_equation_sheet.py`), on a small fixture export
  (`tests/fixtures/export/`) built from the real cases. The harness keeps the module sheet as a snapshot
  (`goldens/fixed/equations.html`); only the Jupiter difference page changed (its links).

### Release fixes (2026-12-01): found while checking the 1.1 GitHub page
- **The tests pass in a copy set up for a real course.** `tests/util.py` and the harness pin
  `CANVAS_HOST` and `EXPORT_REL` to the values the snapshots were made with. The harness also now finds
  the `MODULES` registry by matching its braces, so a registry written on one line no longer breaks it.
  Checked on a copy configured for another university (its own host, export path, project folder and
  modules): all tests pass.
- **Prompt 0 sets `CANVAS_HOST`.** Equations are drawn and checked on it, and export images become live
  links with it. The prompt also runs the tests once the copy is set up.
- **The README gives the right export route:** the Modules page's *Export Course Content* (an offline
  ZIP with `viewer/course-data.js`), not Settings (an `.imscc`).
- **`extract_pages.py`** takes a relative output folder from the project folder (`BASE`), like the other
  scripts, so it no longer matters which folder it is run from.
- **Prompt 2** gives its images and link-rot auditor a heading of its own.
- **Tests:** 177 in all (3 new in `test_setup.py`).

### Equations on their own line are centred (2026-12-01)
- **The rule:** a converted picture, or an addition that is only an equation, that stands alone in its
  paragraph gets `style="text-align: center;"` on the `<p>`, as Canvas's *Align Center* writes it. Other
  styles and the paragraph's id are kept, and an existing `text-align` is left alone. An equation inside a
  sentence stays inline.
- **The redline** shows the centred line without marking the attribute as a change.
- **The quick-fix sheet:**
  - such a card says "centred on its own line", and tells method A to choose *Align Center*;
  - its Copy HTML is the whole line, centred, with the paragraph's own attributes kept;
  - `check-pasted` notes an equation on its own line that is not centred (a note, not a problem).
- **Tests:** 181 in all (4 new).

### Fixes from checking the 1.2 GitHub page (2026-12-01)
An independent check of the 1.2 page against this code found these in the package itself.
- **Quick-fix mode works with any Canvas (`--host`).** Canvas saves each equation's address in full
  (`https://<host>/equation_images/...`), and `check-pasted` refused any host but `CANVAS_HOST`, which a
  copy that was never set up leaves at `swinburne.instructure.com`. So at another university every pasted
  equation failed as "inconsistent".
  - `fixsheet` takes `--host <canvas host>`: the host in the browser's address bar, or a whole address
    copied from it. The sheet keeps it in `decisions.json` (`"host"`), so reruns and `check-pasted` use
    it. A sheet made without `--host` uses `CANVAS_HOST` in `build_lib.py` and keeps nothing, so a later
    edit there still counts. The first line fixsheet prints names the host and where it came from.
  - `check-pasted` uses the sheet's host; its `--host` applies to that check only.
  - When pasted equations name another host, `check-pasted` says so once per host and gives the
    `fixsheet --host` to rerun with, instead of failing each equation as "inconsistent". Anything else
    wrong with such a tag is still reported as itself.
  - A `"host"` edited into `decisions.json` by hand is read the same way (a whole address works), and one
    that is not a host stops fixsheet and check-pasted with a message. `--host` with no value, or on any
    other command, is refused: a project sets `CANVAS_HOST` in `build_lib.py`.
  - Host names are compared ignoring case, here and in the gate.
  - The README section notes it. The toolkit is used on Swinburne's Canvas, the default, so nobody needs
    to type it, and prompt 4 does not mention it.
- **`CANVAS_HOST` is described as it now works** (`build_lib.py`, README setup): equations are drawn and
  verified by that Canvas, the gate checks equation addresses against it, and export image ids become
  live links with it. Before, both said it mattered only for pages built from export HTML.
- **Prompt 1 no longer asks for the impossible on pages with equations.** Each page had to be gate-clean
  before the next, but the gate fails unreviewed equations and the checkers review the whole module only
  at step 7. Now the per-page gate and `progress.py` run with `--allow-unreviewed-equations` until step 7,
  and after `approve` the gate must pass without it before step 8. Step 6 also lists `equations.py verify`
  before the gate, and both gate runs keep `--allow-digit-endash` for a unit that uses it.
  `prompts/resume.md`, the README's recipe and its "Pausing and resuming" say the same, and the commands
  table lists `progress.py`'s flags and the gate's `--allow-digit-endash`.
- **"Migrating from 1.1" below** gains `CANVAS_HOST`, the full-page stop on differing equations and the
  `drop_links` change.
- **`templates/features.html`** shows a stand-alone equation centred, as the engine writes it.
- **README:** the tests take a few seconds, not "about a second"; the build commands run from the folder
  that holds `scripts/`, since every script finds the project through `BASE`.
- **No `ResourceWarning: unclosed file` in the test run:** every file is now closed
  (`equation_fix.py`, `extract_pages.py`, `fetch_images.py`, `commons_search.py`, and five places in the
  tests).
- **`equation_fix.py`'s description** of a content change matches the rule (braces that group nothing).
- **Objectives are "three or four"** throughout the README, as in the house style and the templates.
- **Prompt 2's agent count** includes the cross-page fact-consistency auditor, and so does the README's
  recipe (step 7), with the two equation checkers.
- **No course is named in the release.** Each user brings their own course, and the prompts ask for it
  (`[COURSE NAME / CODE]` in prompt 0, `[COURSE CODE AND NAME]` in prompt 4). This changelog, the README's
  opening, comments in `build_lib.py` and `equations.py`, and three test files now say "a real course" or
  "the second course" instead. This changelog also no longer points at folders outside the release.
- **A typo in a hand-edited `decisions.json` no longer loses every edit.** It was read as "no
  decisions yet", so the next fixsheet run drafted everything afresh and saved over the file. Now
  fixsheet and check-pasted stop with exit 2, and leave the file exactly as it is, when it:
  - is not valid JSON (the message gives the line and column);
  - gives a key twice, which JSON would silently resolve by dropping one (a picture added again instead
    of edited, say);
  - is not an object with `pictures`, `sentences` and `verdicts` of the right kind, or has an entry that
    is not an object, or words not in quotes (the message names the entry).

  A file saved with a byte-order mark (as Windows Notepad does) is read normally. (An older bug, found by
  the review of these fixes.)
- **An independent review of these fixes** found the host points above (a hand-edited host, a second
  fault hidden behind a host, the default host being kept, case, `--host` with no value) and the
  README's recipe; all are fixed.
- **Tests:** 186 in all (4 new for a Canvas other than the one in `build_lib.py`, 1 for a broken
  `decisions.json`).

### Second round from checking the 1.2 GitHub page (2026-12-01)
A second independent check of the page found seven small defects. None gave wrong output or lost data.
- **A linked image in a quote names both flags.** Dropping it needs `drop_images: true` and
  `drop_links: true`, but each refusal named only its own, so the user was refused twice. Both
  refusals now name both, whichever flag is set first. `templates/README.md` (the `outdated` row)
  explains `drop_images`, and that a linked image needs both.
- **No real course id is left in the package.** `gate.py`'s usage line had a live course id, and the
  test fixtures, their snapshots (`goldens/fixed` and `goldens/original`) and one test used two more.
  All are now `12345`. Nothing else in the tests changed.
- **The README's course-id example** uses `https://swinburne.instructure.com/courses/12345`.
- **`build_lib.py`'s `CANVAS_HOST` comment** says quick-fix mode uses that host too, unless fixsheet is
  given `--host` (never needed at Swinburne).
- **Prompt 2's "Latent-MISS lesson"** gives the right reason: a re-run of `attach_refs` checks an
  already-referenced page and asks for a rebuild; it was the first release that skipped it silently. The
  advice (rebuild marker-free, then re-attach) is unchanged.
- **The README's quick-fix step 2** lists `"content": true|false` among a picture's fields.
- **The README's recipe step 7** ends the equation loop: `equations.py approve`, then the gate without
  `--allow-unreviewed-equations`.
- **Tests:** 187 in all (1 new: a linked image, with each order of setting the flags).
- **Prompt 0 says how to name the paste files** (step 4, and the README's setup step 4): exactly as
  `extract_pages.py` names each page (its `slugify` of the Canvas page title), so the paste file, the
  extracted page and the page's spec/build/refs share one name. Before, the name was left to the
  assistant. (A script to create these files was considered and not added: a misnamed file is caught,
  since the build config names each page's paste file and the build stops if it is missing.)

### Third round from checking the 1.2 GitHub page (2026-12-01)
- **`extract_pages.py` takes one fortnight, in either course layout.**
  - **The problem:** it could only take a whole Canvas module, matched as a substring. In a course where
    one Canvas module holds every fortnight under headings, every fortnight's `_work/<slug>/` got all
    its pages. The equation sweep and review, which read every page there, then reported other
    fortnights' pictures as not handled. Also, "Module 1" matched "Module 10", and two pages with the
    same title overwrote each other.
  - **Now:** the name picks one Canvas module or one heading inside a module (the pages under it, up to
    the next heading). It is matched as whole words, ignoring case; an exact name always wins. A name
    matching nothing or more than one module or heading is refused with the candidates listed, and so
    are two pages that would share a file name. Nothing is written when it refuses (exit 1). The
    manifest records the heading.
  - It also refuses an empty selection, a page with no title, and an output folder that already holds
    pages outside the selection (left from a wider extraction), naming them; it never deletes them. A
    missing or blank name prints the usage line (exit 2). A sub-heading inside a fortnight (Canvas
    `indent`) does not end it. Word edges are Unicode-aware.
  - Checked on both real courses' exports: a heading takes only its own pages, and a real pair of
    same-titled pages is refused.
  - The README's recipe (step 2) and commands table show both forms, and say only the fortnight's pages
    may be in `_work/<slug>/`.
  - **Prompt 0:** the export listing also prints each heading (`# ...`), and step 2 says a fortnight is a
    Canvas module or a heading inside one, named exactly. **Prompt 1, step 2:** gives the
    `extract_pages.py` command and says only this fortnight's pages may be in `_work/<slug>/`.
- **The README's directory layout** no longer shows `scripts/` copied into the project, and the build
  commands run from the toolkit folder.
- **`build_page.py`'s description** gives a page slug as its `"live"` example.
- **`progress.py`'s "awaiting paste" count** leaves out empty light-touch (overview) pages, whose live
  HTML is optional, and names them separately.
- **An independent review** of this round found the leftover-pages case, the blank name, the prompts,
  the migration note and smaller points; all are fixed.
- **Tests:** 195 in all (8 new: seven for `extract_pages.py`, one for the count).

### Fourth round from checking the 1.2 GitHub page (2026-12-02)
Edge cases in `extract_pages.py` that a further fact-check found. None gave a wrong page, and none occurs in
the two real courses' exports.
- **A module and a heading with the same exact name** (a module "Weeks 1&2" whose first heading is also
  "Weeks 1&2") were refused. Now they count as one when they hold the same pages; otherwise the module is
  taken, if there is exactly one. A `Note:` line says which was taken. Two modules with one name are
  still refused.
- **Where a heading's pages stop is shown.** A heading's pages run to the next heading at its level, so a
  sub-heading at the same level ("Readings", say) ends the fortnight early. The output now says
  `N page(s), up to the heading "…" (the next at its level): check that is where this fortnight ends`,
  or `to the end of the module`. **Prompt 0:** the listing shows each heading's indent, and step 2 says
  that a fortnight holding a sub-heading at its own indent is extracted by hand.
- **A title that gives no file name** (no letters A-Z or digits, e.g. in Greek) is refused as such,
  instead of as "no title".
- **The README's commands table** lists every refusal.
- **Tests:** 198 in all (3 new).

### README opens with the step-by-step guide (2026-12-02)
- The README now starts with a button and a picture that open the step-by-step guide at
  https://gkacprzak.github.io/course-modernisation-toolkit/, so a first-time reader starts there. Nothing else in
  the README changed. The images are served by the guide site.

### Migrating from 1.1
- **Quotes that span an image are now refused** (they used to delete the image silently). Keep the image
  out of the quote, write it into the fix as `[[eq: ...]]`, or set `drop_images: true`.
- **Pages with equations need `equations.py verify`, the equation checkers and `equations.py approve`**
  before the gate passes.
- **Pictures of equations kept in the course files now fail the gate by name.** They failed before as
  "raw-LaTeX alt text". Convert them with `equations` entries, which the sweep drafts.
- **`CANVAS_HOST` in `scripts/build_lib.py` now matters for equations.** It is Swinburne's
  (`swinburne.instructure.com`) unless a copy changed it. Equations are verified by that Canvas, and the
  gate checks equation addresses against it.
- **A full-page build stops when the live page and the export give different equations** (the mockup and
  redline show the export). Give the image an explicit `equations` entry and rebuild.
- **`extract_pages.py` names one fortnight.** A name now matches whole words, and one matching nothing
  or several modules or headings exits 1 with the candidates. In a course whose fortnights are headings
  inside one Canvas module, a 1.1 `_work/<slug>/` holds every fortnight's pages: delete its `*.html`
  and `*.txt` (not `build_*.json`, `refs/` or `images/`) and extract again by heading. The script
  refuses until they are gone.
- **`drop_links: true` alone no longer drops an image.** An `outdated` quote whose fix leaves out an image
  (a linked picture, say) also needs `drop_images: true`.

## 1.1 — defect fixes and tests (2026-10-26)

Changes since the first release of the toolkit (1.0, left unchanged).
Every fix below was first reproduced on the fixture pages in `tests/fixtures/`. `tests/goldens/original/`
holds what the first release produces for those pages, and `tests/goldens/fixed/` holds what this one
produces. The pipeline refactor was checked to give byte-identical output before any fix was applied.

### Fixed: dashes (`strip_dashes`)
- **Image and link URLs were corrupted.** A dash in a URL (Wikimedia names like `Shoemaker–Levy_9.jpg`)
  was rewritten to `Shoemaker, Levy_9.jpg`, so students got a broken image. Dashes inside URLs are now
  percent-encoded, which browsers treat as the same address.
- **Compound names became lists.** "Hertzsprung–Russell", "Shoemaker–Levy 9", "Earth–Moon" and
  "criss–crossed" turned into "Hertzsprung, Russell" and so on. An unspaced en dash between words now
  becomes a hyphen.
- **Figure captions got minus signs.** Every dash inside `<sup>` became `&minus;`, but the engine wraps
  captions and credits in `<sup>`, giving "Europa − an icy moon, imaged 1996−2003". Only short
  superscripts (exponents and charges) get a minus now. Footnote ranges such as `<sup>1–3</sup>` become
  `1-3`.
- **Negative numbers lost their sign.** "around –145 °C" became "around, 145 °C". A dash directly before
  a number is now a minus sign.
- **Ranges in more forms.** "10³–10⁴" became "10³, 10⁴" and "0.8 AU–1.1 AU" became "0.8 AU, 1.1 AU".
  Both now read as ranges ("to"), helped by a longer unit list (AU, pc, ly, cm, nm, µm, °C, %, eV, Hz…).
- **Leading dashes left a stray comma.** A dash opening a paragraph or list item ("`<p>– item`") gave
  "`<p>, item`". It is now dropped.
- **Numeric dash entities slipped through.** `&#8212;` and `&#x2013;` got past the dash removal, the
  build's own check and the gate. All three now treat them as dashes (`count_dashes`).

### Fixed: unsafe text edits (`outdated`)
- **Glossary links were dropped.** When a quote covered a glossary link, the link was silently deleted,
  against the house rule. The link is now carried over automatically, and the build prints a note,
  when the fix mentions the linked word as often as the quote does (the same mention keeps the
  link); a dropped line break is noted too. Curly and straight apostrophes count as the same. Empty anchors and buttons are kept.
  Otherwise the build refuses and prints the link HTML to paste in; links that wrap an image are always
  refused. `"drop_links": true` drops links on purpose. On a real course, rewriting each of
  the 1,945 sentences that contain a glossary link silently deleted 3,142 links, 64 superscripts or
  subscripts and 482 bold/italic tags with the first release. This one applies 1,849 of those edits
  with no link, superscript or subscript lost (bold/italic losses are named in a note) and refuses
  the other 96 with a message saying what to do.
- **Superscripts and subscripts were silently lost.** A fix written as plain text deleted every `<sup>`
  and `<sub>` in the quote, so "10<sup>8</sup> km" became "108 km". The edit is now refused unless the fix
  includes that markup (`"drop_formatting": true` accepts the loss). Bold and italic dropped by a fix
  (e.g. a bolded key term) are named in a note.
- **Formatting was broken.** A quote starting or ending inside `<em>`/`<strong>`/… left an unclosed tag.
  If the other half of the tag sits right at the edge of the quote, the edit now takes it in (and says
  if the fix loses the formatting). Otherwise the edit is refused, as are quotes that cross a paragraph
  or list boundary or contain a footnote marker.

### Fixed: matching quotes and anchors
- **Spaces around an empty tag stopped collapsing.** Text such as "investigate ⟨span⟩ the" read as
  "investigate  the" (two spaces), so a quote or anchor typed normally was "not found". This happened
  in 2,665 places across a real course's pages. Whitespace on both sides of a tag now collapses to one
  space (words joined by a tag with no space, like "gravity⟨br⟩and", still read as one word).

### Fixed: the hero
- **Figures with attributes weren't matched.** A first figure with attributes (common in live Canvas
  HTML, e.g. `<figure class="…">`) was missed. The hero was then added on top, the title appeared twice
  and the old figure stayed, while the mockup and redline (built from the export) looked fine.
  Attributes are now accepted.
- **A title heading with no figure under it is now replaced too.** It must have `id="1"`/`"index"` or
  read exactly as the hero title, so a real first heading such as "Introduction" is never replaced.
- **Heading ids were lost.** The replaced heading's `id` (e.g. `index`) was dropped. It now moves onto
  the hero, and a hero placed on top never takes an `id` already on the page (no more `id="1-2"`).
- **The hero says what it removed.** The build prints a note naming the figure. `"keep_top_figure": true`
  in the hero keeps that figure under the banner.
- **Live and export pages can't diverge silently.** The full-page build stops if the live HTML would
  place the hero differently from the export that reviewers see. `"hero_mode"` pins the intended result.
  An empty live-HTML file now stops the build with "paste the live HTML first".

### Fixed: references (`attach_refs.py`)
- **Half-referenced pages were written.** When an anchor didn't match, the page was still written with
  the marker missing, and the next run skipped it and exited 0. Such a page is no longer written, so
  every rerun fails until it is fixed.
- **Reruns didn't check anything.** Rerunning on an already-referenced page now checks that its markers
  and list still match the refs file (refs added, removed or re-anchored are caught).
- **A missing full page was ignored.** It used to exit 0; it is now an error.
- **Markers could land inside a link.** A marker whose anchor ended inside a link created nested links.
  It now goes after the link.

### Fixed: tracking and review
- **The redline didn't show everything that ships.** It was a second copy of the build logic and had
  drifted. It omitted raw edits, deleted list items, replaced bare images, self-check placement before
  a named heading, and spelling, dash and link-unwrap changes. It also replaced a different text span
  from the build, filtered references differently and didn't escape `&`. It now runs the same pipeline
  as the build with a recording writer. It also builds the page plainly and **refuses to write** if the
  two differ, so it can never drift again, and it exits 1 on any unplaced edit.
- **`progress.py` missed unstarted pages.** It only saw pages that already had JSON files, so an
  unstarted page was invisible and it could report "nothing outstanding". It now lists every drop-zone
  file ("AWAITING PASTE" while the placeholder is empty) and fills in the `live` column. A page only
  counts as DONE once it is built, its references are attached and the gate is clean.
- **The gate passed pages whose references were never attached.** It now fails a page whose refs file
  lists references that are not on the page.

### Fixed: spelling (`uk_spelling`)
- **Cited titles were respelled.** The original bibliography's paper titles got British spelling. The
  References section, `<code>`/`<pre>` and URL-like text (e.g. displayed link text `www.color.org`) are
  now left alone.
- **The word list was too short.** It now covers -ise verbs in every form (analyse, realise, ionise,
  organise…), centre, grey, fibre, kilometre, modelling, travelled, catalogue, artefact, manoeuvre,
  palaeontology, towards and more. Words whose capitalised US form names things (Goddard Space Flight
  *Center*, World Health *Organization*, Department of *Defense*) are converted in lower case only, and
  the build lists any capitalised ones it left alone. "gray" after a number (the SI unit) is kept.
- **Deliberately not converted:** meter (a light meter), micrometer (an instrument), program (software),
  disk, percent, geological era names.

### Added
- `tests/`: 73 standard-library tests, run with `python3 -m unittest discover -s tests`. They cover
  every class above plus an end-to-end run of the command-line pipeline on two fixture pages (one in
  each course style), compared with the reviewed snapshot.
- `CANVAS_HOST` constant in `build_lib.py` (it was hard-coded to `swinburne.instructure.com`).
- Optional `light_touch` list per module in `MODULES`, so overview pages don't count as unfinished.
- Documentation for options that already worked but weren't written up: `remove_li`,
  `selfcheck_before`, `replace_after_heading`/`is_heading`/`nth`, refs `label`/`include`/`resolves`,
  and the `images/<key>.json` format `fetch_images.py` reads.

### Changed internally
- `build_lib.apply_page` is now the single edit pipeline, with positions found by shared locators.
  `build_page.py` exposes `build(mod, key, mode)` and `build_redline.py` exposes `build_redline(mod, key)`.
  The old helpers (`apply_replace`, `apply_insert_after`, `insert_objectives`, `insert_selfcheck`) stay
  as thin wrappers.
- Removed dead code (`insert_hero`, `fig`, `src_fn`, an unused `REFBLOCK`); files are now opened and
  closed properly.

### Tested on a real course
The fixed toolkit was run over all 35 content pages of a real course's export (placeholder specs), next to
the first release. Every build, full page and redline succeeded in both; the gate's findings were
identical; and the 44 places where the paste-ready pages differ were each checked in context (all are
corrections: dashes, spelling and a kept heading id).

### Migrating an existing project
- **Re-check anchors written against the old output.** Reference or figure anchors that matched the old
  output ("Earth, Moon", "around, 145", a respelled cited title) no longer match. The build or
  `attach_refs` reports each one by name; re-anchor it to the new text.
- **Some specs are now refused.** A quote that crosses a glossary link is refused when the fix doesn't
  mention the linked word as often as the quote does, with the link HTML printed for you to add.
- **Rebuilt pages differ slightly.** Rebuilding a page that was already pasted into Canvas gives
  slightly different, corrected output (dashes, spelling, kept links, hero id). Re-paste it if you want
  the fixes live.
