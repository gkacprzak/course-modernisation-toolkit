# _live-html: drop each page's live Canvas HTML here (REQUIRED per content page)

Put a copy of this file at `_live-html/HOW-TO.md` in your project. This folder holds one HTML file per
Canvas content page, grouped by module (`module-1/`, `module-2/`, …). The files start as empty
placeholders; you paste each page's live HTML into the matching file.

## What you do, per content page
1. In Canvas, open the page, click **Edit**, then the **`</>`** (HTML) button.
2. **Select all** (Cmd/Ctrl-A) and **copy**.
3. Open the matching file in `_live-html/module-N/` (its `_PASTE-HERE.md` maps filename ↔ Canvas page)
   and **paste over the placeholder**, then save.

You don't paste into the chat — just drop each page's HTML into its file as you go.

## Why this is required (don't skip)
The offline export is fine for research and for the preview **mockups**. But the paste-ready
**FULL-PAGE** must be built from each page's **live HTML**, because the export's image references are
not always the live ones: some pages are imported content that the live course re-hosted under
different Canvas file ids, and a full-page built from such an export shows students broken images. The
live HTML carries the correct references.

**Quick check of whether a page truly needs its live HTML:**
`grep -oE 'api/v1/courses/[0-9]+' <export-page>.html | sort -u`. If every id is your live course id,
the export matches live. If any other id appears, that page MUST be built from the live HTML you drop
here. When in doubt, paste the live HTML; it is always the safe source of truth.

## Status convention
- Content pages get the full treatment (live HTML needed).
- Overview / reflection pages get light-touch edits only; their live HTML is optional.
