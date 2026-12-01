# Prompt 1 — Build one module (paste per module)

Use after setup (prompt 0) and after you've pasted the module's live HTML into `_live-html/<slug>/`.
This runs the full research → author → build → review loop for one module, then pauses.

---

Let's build **[MODULE NAME, e.g. "Weeks 5 & 6 — Geology"]** (`<mod>` = **[N]**, slug = **[module-N]**).
I have pasted the live Canvas HTML for its content pages into `_live-html/<slug>/`. Follow the toolkit
README's per-module recipe and the house style. Work through it, but PAUSE for my sign-off at the end
before the next module.

**Checkpoint rhythm (so an interrupted run resumes cleanly):** a module is several pages of agent work,
which can outlast a single session/usage limit — so treat **one page as the unit of work**. After you
finish each page (built + gate-clean + verified), do three things: (1) run `python3 scripts/progress.py`
[`--allow-digit-endash` if this unit keeps digit ranges] [`--allow-unreviewed-equations` until step 7
approves the module's equations] and append a one-line entry to `RESUME.md`;
(2) show me a short status — "page X done, gate clean; N of M pages left; next is Y"; and (3) **ask
whether to proceed to the next page or pause here.** If you sense you are approaching a limit, finish
the current page to a clean boundary, update `RESUME.md`, and stop — a fresh session resumes with
`prompts/resume.md`. Never stop mid-page with half-applied edits.

**Pages with equations:** the equation checkers review the whole module in step 7, so until then the gate
fails each equation as "not reviewed". For the per-page checkpoint, run the gate and `progress.py` with
`--allow-unreviewed-equations`: every other check must still pass. After step 7, the gate must pass
without it.

1. **Course-id safety check.** For each pasted page,
   `grep -oE 'api/v1/courses/[0-9]+' <file> | sort -u` — confirm every id is our live course id (if any
   other id appears, flag it; that page must be built from live HTML anyway).

2. **Extract + digest.** Pull each page from the export into `_work/<slug>/` as `<page>.html` and a
   readable `<page>.txt`: `python3 scripts/extract_pages.py "<this fortnight's Canvas module or heading>"
   _work/<slug>`. Only this fortnight's pages may be in `_work/<slug>/` (the equation sweep reads every
   page there). Read every `.txt` and list the dated facts / claims to modernise per page.

3. **Research + imagery agents, per page (run in the background, ~2 agents/page):**
   - **Research agent** — give it the page's specific dated facts. For EACH: the current value/status;
     a PRIMARY peer-reviewed reference formatted `Author, A., et al. YEAR, Journal, vol, page`; the DOI
     as a bare string, **verified by fetching `https://api.crossref.org/works/<doi>` and confirming the
     returned title/authors match** (report the confirmed title); and a short quotable supporting fact.
     If no DOI, say "NO VERIFIED DOI" — never invent one. Tell it to flag anything I proposed that is
     wrong, oversimplified or contested, and how to soften it.
   - **Imagery agent** — a hero + a few key figures. For EACH: a direct hotlinkable URL (prefer
     Wikimedia Commons originals on `upload.wikimedia.org`), the Commons file page, the licence (PD /
     CC BY / CC BY-SA only), the credit, a one-line caption + short alt text, and pixel dimensions.
     Tell it to actually fetch each URL and confirm it returns a live image; no dead links.

4. **Crossref-verify every DOI yourself** in one batch before using any of them (fetch
   `api.crossref.org/works/<doi>`, confirm the title matches the cited paper). This is the credibility
   gate — do not skip it.

5. **Author the three JSON files per page** (schemas in `templates/`): the spec
   (`_work/specs/<slug>/<key>.json`), the build config (`_work/<slug>/build_<key>.json`), and the refs
   (`_work/<slug>/refs/<key>.json`). Follow the anchor rules in the README ("Anchor gotchas"): author
   anchors from the real HTML with tags stripped; use `raw` for subscript/list edits; anchor additions
   and refs to `<p>` body text unique to the page; keep ref anchors in the post-`uk_spelling` spelling.
   **Equations:** run `python3 scripts/equations.py sweep <mod>`, review the `equations` list it prints for
   each page, and paste it into the spec:
   - confirm any entry with a `_check` note; for an alt the old CMS cut off, open the named picture and
     write the LaTeX from it;
   - fix the LaTeX wherever a `check:` line under an item is right;
   - single-symbol pictures come as `"text"` entries, typed as text.

   Write new equations as `[[eq: LaTeX]]` (backslashes doubled in JSON). After the full-page build, run
   `python3 scripts/equations.py verify <mod>`, then `python3 scripts/equations.py review <mod>` for the
   equation checkers' worksheet (step 7). The gate refuses unverified, failing or unreviewed equations.

6. **Build each page** and fix any reported anchor miss, then reconcile refs:
   ```
   python3 scripts/build_page.py <mod> <key>            # mockup
   python3 scripts/build_page.py <mod> <key> fullpage   # paste-ready
   python3 scripts/attach_refs.py <mod> <key>           # markers must reconcile N/N; exits non-zero on a miss
   python3 scripts/build_redline.py <mod> <key>         # review-only redline
   python3 scripts/equations.py verify <mod>             # only if the module has equations
   python3 scripts/gate.py <mod> [--allow-digit-endash] [--allow-unreviewed-equations]   # fail-loud QA (run last)
   ```
   `build_page` fails loud on any unplaced anchor and `attach_refs` fails loud on any unplaced marker —
   fix the spec/refs and rebuild, never hand-edit the built HTML. Then **`gate.py <mod>` is the QA**: it
   checks 0 em/en dashes, course-ids, tag balance, duplicate ids, the footnote marker↔References
   bijection, alt-text quality, mixed-content srcs, relics, and lists any `REPLACE_AFTER_UPLOAD` left to
   upload. Fix every FAIL at the JSON layer and re-run until it passes. Until step 7, add
   `--allow-unreviewed-equations` on a module with equations: it lets through only "equation not
   reviewed", which step 7 clears. (If markers reconcile but you want them in first-appearance order,
   reorder the refs JSON by anchor position and re-attach.)

7. **Run the multi-agent verification pass** (prompt 2) over the built pages, re-verify every finding
   yourself, apply fixes to the JSON, rebuild, and re-verify. If the module has equations, this includes
   the **two equation checkers**. Once their findings are fixed and `equations.py verify` passes, record
   the sign-off with `python3 scripts/equations.py approve <mod> --by "<checkers>"`. Then run
   `python3 scripts/gate.py <mod>` and `python3 scripts/progress.py <mod>` [`--allow-digit-endash` on
   both if this unit keeps digit ranges] **without** `--allow-unreviewed-equations`: every page must be
   gate-clean and DONE before step 8.

8. **Document + present.** Write/refresh `Module-N/new-images/credits.csv` and `Module-N/CHANGES.md`,
   update the README tracker, and show me the redline + full-page links with a short summary of the
   headline modernisations and anything you had to soften or drop. Then PAUSE for my sign-off.
