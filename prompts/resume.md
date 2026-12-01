# Prompt R — Resume an interrupted run (paste to a fresh session)

Use this when a previous session ended (a usage/plan limit, a crash, or you just stepped away) and you
want a new session to pick up cleanly. Nothing is lost: the build artefacts on disk are the source of
truth, and `progress.py` reads them.

---

You are resuming a Canvas course-modernisation run using the Course Modernisation Toolkit in this
directory. Do NOT start fresh or redo finished work. First, work out exactly where we are:

1. **Read the status from disk:** run `python3 scripts/progress.py` (add `--allow-digit-endash` if this
   unit keeps digit-range en-dashes). It prints, per module, which pages are AUTHORED / BUILT /
   gate-clean, and names the NEXT unfinished page. If a module's equations are not yet approved
   (`equations.py approve`, prompt 1 step 7), its pages fail the gate as "equation not reviewed": run
   `progress.py <mod> --allow-unreviewed-equations` to see whether anything else is unfinished.
2. **Read `RESUME.md`** at the project root (the running journal of what was done and any open notes /
   pending sign-offs / decisions the human still owes). If it is missing, rely on `progress.py`.
3. **Report back to me** in a few lines: how many pages are built and gate-clean, the next unfinished
   page, and anything flagged as awaiting my input. Then **ask whether to continue from there** — do not
   silently resume revising pages.

Once I confirm, continue the per-module recipe (README + `prompts/1-build-a-module.md`) from the next
unfinished page, keeping the same checkpoint rhythm: after each page, update `RESUME.md`, show me the
status, and ask before moving on. If you sense you are approaching a limit, finish the current page,
update `RESUME.md`, and stop at a clean boundary rather than mid-page.
