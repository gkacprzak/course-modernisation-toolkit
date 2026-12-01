# Prompt 3 — Final validation pass (before sign-off)

A fresh adversarial sweep of the FINISHED, already-fixed artifacts — the last check before you paste a
module into Canvas. Same idea as prompt 2 but framed as "final pass": tell the agents the earlier
review round already ran and fixes were applied, so they are the final check; be adversarial but fair,
flag only GENUINE remaining issues, and confirm what is sound. Run one holistic reviewer per page + one
cross-page figures/references specialist.

**Run the mechanical gate FIRST — it must pass before the human/agent read is worth doing:**
```
python3 scripts/gate.py <module>      # or a folder/file path; 0 = clean, 1 = ship-blocker
```
It fails loud on em/en dashes, stray course-ids, tag imbalance, duplicate ids, footnote marker↔list
gaps, alt-text defects (empty/decorative-mismatch/raw-LaTeX/filename), mixed-content image srcs, and
dead-tech / slide relics. For equations it fails any that are not consistent, not verified, or not
recorded as reviewed by the two equation checkers (prompt 2, `equations.py approve`), and it lists the
automatic LaTeX checks as warnings. It also lists any `REPLACE_AFTER_UPLOAD` placeholders still to upload. Fix
every FAIL at the spec/config (or bespoke-HTML) layer, rebuild + re-attach, and re-run until clean.
The agent read below is for the things a machine cannot judge (claim support, figure aptness, pitch).

---

## Holistic per-page reviewer (one per page)

You are the FINAL-PASS reviewer of a finished, already-fixed page before sign-off. Read
`[full-page path]`. An earlier review round already ran and fixes were applied; you are the final check.
Be adversarial but fair — flag only genuine remaining issues, and confirm what is sound. Assess four
dimensions (quote text, give a fix, rank MUST-FIX / SHOULD-FIX / minor):

1. **Correctness** — every newly added/changed statement accurate and current for [YEAR]; no NEW claim
   contradicts RETAINED original text. Spot-check the key modernised facts and confirm no stale
   survivors of the old numbers remain.
2. **References** — do the new footnote refs each genuinely support the exact sentence their `[n]` sits
   on? Markers ascending, ApJ format. Flag any citation that doesn't back its claim.
3. **Good use of figures** — the hero + new figures: well placed by the text they illustrate,
   non-redundant with retained images, captions accurate (not over-claiming), credits/licences right.
4. **Note quality** — read the added prose as a student would: clear, accurate, well-pitched; British
   spelling; no em/en dashes; the objectives box and three self-checks read well and test the right
   concepts.

If a dimension is clean, say so. Don't invent problems or re-flag things already fine.

## Cross-page figures + references specialist (one, all pages)

Read all the module's `full-page/*.html`. Two jobs:
- **Figure aptness:** for each newly added image (hero background + `<figure>` hotlinks), actually
  FETCH and LOOK at it, and confirm it IS the image the caption claims; report OK/DEAD, any
  caption-image mismatch, wrong credit, or missing CC/CC-BY-SA attribution; and whether it is the
  right/best image for its point and non-redundant with the page's retained images.
- **Reference quality across pages:** numbering contiguous and ascending by first appearance on each
  page; consistent ApJ format and journal spelling; no duplicate/orphan entries; the new list sits
  under the References heading ahead of the untouched original bibliography; and any source reused
  across pages has one consistent entry per page.

Report per page + a short overall verdict. Verify images by fetching. If everything is sound, say so.

---

**After the agents report:** re-verify anything raised, apply fixes to the JSON, rebuild + re-attach +
redline, re-run QA, and record the round in CHANGES.md. Then present for sign-off.
