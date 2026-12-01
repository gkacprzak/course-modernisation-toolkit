# Prompt 2 — Multi-agent verification pass (run over the BUILT pages)

The adversarial review that catches wrong facts, unsupported citations, dead links and markup breaks
before you ship. Fan out **independent** background agents over the built `full-page/*.html`, then
**re-verify every finding yourself** and apply fixes to the JSON (never straight to the built HTML),
rebuild, and re-verify. For an N-page module, run N per-page reviewers + 1 references + 1 cross-page
fact-consistency + 1 images, and, if the module has equations, 2 independent equation checkers.

Give each agent the file path(s) and tell it: modern content was added invisibly to a
current-[YEAR] update; find GENUINE problems only, don't rubber-stamp; quote the offending text,
give a fix, rank MUST-FIX / SHOULD-FIX / minor; if a dimension is clean, say so.

---

## Per-page reviewer (one per page)

Read `[full-page path]`. Assess and report:
1. **Correctness** — every newly added/changed statement is accurate and current; list the key new
   claims and check each. Flag anything wrong, overstated or mis-dated.
2. **Internal contradictions** — does any new sentence contradict RETAINED original text elsewhere
   (a date, a number, a superseded claim)? The retained text is years old; flag new-vs-old clashes.
3. **Retained-content errors** now clearly wrong that were left unaddressed (important ones only).
4. **Markup** — any added `<p>` that landed inside a list item, figure caption, heading or glossary
   `<a>` (broken nesting); malformed figures; the three self-check `<details>` and the objectives box
   present and sensible; no stray unmatched tags introduced by an edit.
5. **Self-checks** — are the three Q&As scientifically correct and consistent with the page?
6. **References** — does each new footnote `[n]` sit on a sentence its cited paper genuinely supports?
   Markers 1:1 with the list, ascending.
7. **House style** — British/Australian spelling and NO em/en dashes in the added text; clear,
   well-pitched prose.

## Reference-integrity auditor (one, all pages)

Read all the module's `full-page/*.html`. For every newly-added footnote reference:
1. **Claim support (most important):** read the sentence carrying each `[n]`, then judge whether the
   cited paper (by title/authors/journal/year) genuinely supports THAT specific claim. Flag mismatch
   or over-reach. (DOIs are already Crossref-checked — focus on claim-support and marker placement.)
2. **Marker integrity:** every `[n]` resolves to an entry; numbering contiguous and ascending; no
   orphans; a reused source gets a consistent single number per page.
3. **No fabrication; format:** ApJ style, journals spelled consistently, any two-author "&" escaped.
4. Confirm the new list sits under the References heading ahead of the original bibliography (not
   clobbering it), and markers were added only to NEW claims.

## Cross-page fact-consistency auditor (one, all pages) — the merge-seam class

Read ALL of the module's `full-page/*.html` **together**. The single worst defect class in practice is
a fact that was updated on one page but not another, so the course now contradicts itself across pages
(e.g. a moon count that reads 79 on one page and 95 on another; a diameter, distance or date that drifts
between pages). Per-page reviewers cannot see this — you must compare across pages.
1. Build a small table of every **quantitative or named fact that appears on more than one page**
   (counts, diameters, distances, dates, ratios, "first/largest/closest" superlatives). List each value
   and the page it is on.
2. Flag every fact whose value **differs between pages**, and every place a modernised value on one page
   leaves a stale value on another. Recommend the ONE canonical value (with its source) to use everywhere.
3. Note any fact stated once but implied differently elsewhere (a "half-updated" passage).
Report the disagreements as a list of (fact, page A value, page B value, recommended canonical value).

## Images and link-rot auditor (one, all pages)

Read all the module's `full-page/*.html`.
1. **New images:** for each hero background URL and each new `<figure>` image on `upload.wikimedia.org`
   (or wherever you host), **fetch it** (retry once on HTTP 429 before calling it dead) and confirm a
   live image; then confirm it actually matches its caption/alt and that CC/CC-BY-SA images name source
   + licence. Report OK/DEAD + any caption mismatch or credit gap.
2. **Retained images:** confirm they all reference the live course id (grep); note any other id.
3. **External link rot:** scan external `<a href>` (exclude your Canvas host, `doi.org`, and glossary
   links). Fetch the dead-prone ones (old deep links, retired domains, "follow this link" targets) and
   list the CONFIRMED-dead ones (URL + link text + page) so they can be unwrapped via `unwrap_links`.

## Equation checkers (TWO, independent; only if the module has equations)

First run `python3 scripts/equations.py review <mod>`. It writes `_work/<slug>/equations-review.md`, a
numbered list of every equation and typed symbol, with:
- the words around it;
- the old picture (its file on disk when the export has one, and its alt text as stored);
- the new LaTeX or text and its render URL;
- whether it is verified;
- the automatic checks.

Give the worksheet to **two separate agents**. Neither sees the other's report: two independent reads
catch what one misses. Tell each:

You are checking the equations of a course page before it ships. Work through
`[worksheet path]` item by item. Canvas will draw each LaTeX string exactly as written, so a wrong
equation looks perfectly fine. For EVERY item report OK, FIX (give the corrected LaTeX, and the
reason) or NOTE, ranked MUST-FIX / SHOULD-FIX / minor:
1. **Transcription:** does the LaTeX say exactly what the old picture said?
   - When a picture file is listed, open it and compare symbol by symbol: digits, exponents, signs,
     subscripts, prescripts.
   - When there is no file, compare with the alt text as stored, and say so.
   - Where the alt was damaged or cut off, check the repair or the transcription especially carefully.
2. **Science:** is the equation correct?
   - Constants and their exponents, powers and roots, proportionality versus equality.
   - Units and dimensions agree.
   - Nuclear reactions conserve mass number and charge; chemical equations balance.
   - Standard notation (isotopes as {}^{A}_{Z}X).
   - Flag a physically significant omission, such as the antineutrino in beta decay, as SHOULD-FIX or
     minor, and say whether the page's own text relies on it.
3. **Context:** does it agree with the words around it, and with the other equations on the page? This
   covers the symbols defined, the values quoted in the text, and a "where G = ..." that follows it.
4. **How it reads once rendered:**
   - prescripts sit on the symbol they belong to, not on an arrow or a number;
   - a space between a number and its unit;
   - nothing that a student would misread.

   Fetch the render URL if in doubt.
5. **Typed symbols:** is the character right in its sentence (~ for "approximately", | as an
   absolute-value bar, and so on)?

The automatic checks listed under an item are hints. Confirm or dismiss each one. If everything is
sound, say so; don't invent problems.

**After the two checkers report:**
1. Compare the reports. Re-check any disagreement, and every MUST-FIX, yourself.
2. Fix the LaTeX in the spec's `equations` entries (or `[[eq: ...]]`), rebuild, and run
   `equations.py verify`.
3. Only then record the sign-off: `python3 scripts/equations.py approve <mod> --by "<checkers>"
   --notes notes.json`. Here `notes.json` maps each equation's LaTeX to the reconciled finding, e.g.
   `"both checkers: matches the picture"`. The gate refuses any equation without a sign-off.
4. The module's equations sheet (`<deliver>/changes-highlighted/equations.html`, numbered like the
   worksheet) then shows each equation reviewed, with its note. Show it to the course owner alongside the
   difference pages.

A content change, such as adding a missing particle, changes what students are taught, so put it to the
course owner rather than making it silently.

---

**After the agents report:** re-verify each finding against the source/HTML yourself; apply fixes to
the spec/build/refs JSON (never straight to the built HTML); rebuild the affected pages; re-run
attach_refs and the redline; then run the mechanical gate: **`python3 scripts/gate.py <module>`**
(dashes, course-id, tag balance, duplicate ids, footnote marker↔list bijection, alt quality, relics,
placeholders). Record the fixes in CHANGES.md.

> **Latent-MISS lesson (learned the hard way):** rewording a sentence can orphan a `refs/*.json` anchor
> and drop its marker. (The first release's `attach_refs` then skipped the already-referenced page and
> hid it; now a re-run checks such a page against its refs file and asks for a rebuild.) So **after any
> reword batch, do a full marker-free rebuild then re-attach** (`build_page … fullpage` regenerates the
> page without markers, so the re-attach must place every one) — `attach_refs` exits non-zero on any
> unplaced marker, and `gate.py` re-checks the marker↔list bijection. Don't hand-edit a marker into the built HTML; fix the anchor and rebuild.
