# Prompt 4: fix a course's equations by hand (no project)

Use this when a course's equations need fixing but the course is not being fully modernised. A typical
case is pictures of equations on the retired SAO CMS, which no longer load. It works from the course's
Canvas export alone; no project, live HTML or specs are needed. The result is a fix sheet the course owner
works through in Canvas by hand: each card has the LaTeX and HTML to copy, sentence edits and a tick-box.
Only the equations (and any agreed sentences) change. Nothing is pasted over a whole page, so the
export's rewritten links can never reach the course.

Fill the [SQUARE-BRACKET] blanks and paste this to an agent-capable assistant in the toolkit folder.

---

Fix the equations of [COURSE CODE AND NAME] from its export at `[PATH]/viewer/course-data.js`. Write
everything to `[OUTPUT FOLDER]`. Never change the export.

1. **Draft.** Run
   `python3 scripts/equations.py fixsheet [PATH]/viewer/course-data.js --out [OUTPUT FOLDER]`.
   It writes the following, and exits 1 while anything needs a person:
   - `index.html`, the sheet;
   - `pages/<page>/today|after|changes.html`;
   - `worksheet.md`, for the equation checkers;
   - `decisions.json`, every decision drafted from the old alt text.
2. **Resolve every "Needs you" card,** by editing `decisions.json` and never the HTML:
   - **The alt text was cut off:** the old CMS cut it at a quote mark. The `_check` names the picture
     file: open it, write the LaTeX it shows, and add `"confirmed": true`.
   - **A suggested repair** (the old CMS turned `+...+` or `^...^` into tags): check it against the words
     around it and the same equation elsewhere in the course, then add `"confirmed": true`.
   - **A picture that is not really an equation:** `"skip": true` with a `"why"`.

   Rerun step 1 until it reports nothing that needs you. If it says `decisions.json` cannot be used,
   correct the line or entry it names; nothing in the file was changed.
3. **Read the automatic checks** on each card: a superscript on the wrong symbol, a number running into
   its unit, a reaction that does not balance.
   - Fix the LaTeX in `decisions.json` where they are right. Rendering fixes need no owner decision.
   - A picture that still displays stays optional after a rendering-only fix.
   - An entry whose content really changes becomes "Fix: the equation changes". This is detected
     automatically; `"content": true` or `false` overrides it.
4. **Run the two equation checkers.** Give `[OUTPUT FOLDER]/worksheet.md` to two separate agents with the
   "Equation checkers" instructions from prompt 2. That worksheet replaces the `equations.py review` step
   there, which needs a project. Each agent writes a report, and neither sees the other's.
5. **Reconcile.**
   - Re-check every disagreement and every MUST-FIX yourself, against the picture files, the export pages
     and the physics.
   - Apply agreed **rendering** fixes in `decisions.json` (with a `"why"`).
   - Record each item's outcome in `decisions.json` under `"verdicts"`, keyed by the item's key from the
     worksheet: `{"verdict": "OK|FIXED|FIX|DECIDE|NOTE", "note": "..."}`.
   - Write the notes to the course owner ("your decision"), since they read the sheet.
   - Write a short summary (agreement, fixes, open questions) next to the sheet.
6. **Ask the owner about content.** Anything that changes what is taught (a missing particle, a wrong
   value, a wrong sentence next to an equation) is the owner's call: mark it DECIDE and ask. Once decided:
   - a changed equation goes in its `"latex"` with a `"why"`, plus `"content": true`, so a picture that still
     displays is marked to be replaced (the automatic test can miss a small change);
   - a sentence on a page with no pictures of equations gets a card of its own;
   - a sentence goes in `"sentences"`, as `{"page", "find", "replace", "near", "label"}`. The `find` must
     occur exactly once in the page's HTML, with no markup inside it.
7. **Rerun step 1, without `--no-verify`.** It must exit 0: nothing needs you, every equation is verified
   and renders, and every sentence edit is usable. Its summary line must also show 0 cards without a
   verdict and 0 still FIX or DECIDE. Then hand the sheet to the owner. They fix each card in Canvas,
   either with method A (the equation editor) or method B (the HTML editor), and tick it off.
8. **After pasting (optional, recommended).** The owner copies a fixed page's HTML out of Canvas (Edit,
   then `</>`, then select all) into `[OUTPUT FOLDER]/pasted/<page>.html`; each page on the sheet names its
   file. Then run `python3 scripts/equations.py check-pasted [OUTPUT FOLDER]`. It reports any old picture
   still there (an optional one may stay), any equation missing or inconsistent, any typed symbol missing
   from its sentence, and any sentence edit not made. The sheet shows the result on each page.
