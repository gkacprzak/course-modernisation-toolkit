# The three per-page JSON files

For each page you author exactly three small JSON files. JSON has no comments, so the `*.example.json`
here are valid, copy-and-edit starting points; this file annotates every field. `<key>` is the page
slug (the filename stem, shared by all three).

## 1. spec — `_work/specs/<slug>/<key>.json`  ([spec.example.json](spec.example.json))

The modernisation itself.

| Field | Meaning |
|---|---|
| `_file` | The page slug `<key>` (must match the `.html`/`.txt` extracted into `_work/<slug>/`). |
| `_title` | Human title (used in the mockup shell). |
| `uk_spelling` | `true` → convert a curated US→British set in text only (never tags/URLs) at finalise. |
| `localise_footnotes` | `true` → repoint legacy footnote back-links to on-page anchors, or unwrap dead ones; strip empty footnote scaffolding. |
| `outdated` | `[{quote, fix, drop_links?, drop_formatting?, drop_images?}]`. Replace a dated sentence. `quote` is matched **tolerantly** (tags, whitespace, entities, quotes normalised) — use readable text; it must match exactly once. A link inside the quote is carried into the fix when the fix mentions its text as often as the quote does (the same mention keeps the link); empty anchors/buttons are kept; otherwise the build refuses and prints the link HTML to include (`drop_links: true` drops it on purpose). A quote crossing a paragraph/list boundary, or cutting formatting in half away from its edge, is refused (use `raw`). A `<sup>`/`<sub>` in the quote must appear as HTML in the fix (else refused: 10<sup>8</sup> would become "108"); bold/italic the fix drops is noted. `drop_formatting: true` accepts losing formatting. An image in the quote (an equation, say) is refused unless the fix keeps as many images (write an equation as `[[eq: LaTeX]]`); `drop_images: true` drops it on purpose, and a **linked** image needs `drop_links: true` as well. |
| `raw` | `[{find, replace, only?}]`. **Exact-HTML** replace for things the tolerant matcher handles badly (subscripts `M<sub>Jup</sub>`, whole `<ul>` lists, markup). `only:"fullpage"` or `"mockup"` if the two sources differ there. Must match once. |
| `remove_li` | `["anchor"]` → delete the whole `<li>` containing the anchor text (e.g. a fabricated reference). |
| `equations` | `[{img, latex, expect?}]` → replace the image whose tag contains `img` (e.g. `tex/13f64252`, or `files/<id>` for a picture kept in the course files) with a Canvas equation image of `latex` (every backslash doubled in JSON). For a picture of one symbol use `{img, text}` instead (`"text": "~"`): it is typed as text. `img` must match exactly `expect` images (default 1). Only listed images are converted; `python3 scripts/equations.py sweep <mod>` drafts the list from each picture's alt (a `_check` key marks a suggested repair to confirm, or an alt the old CMS cut off, with the picture file to read the equation from; the build ignores keys starting with `_`). Every equation is then checked by two agents and recorded with `equations.py approve` before the gate passes. A quote that spans an image is refused unless the fix keeps it; `drop_images: true` on an `outdated` item drops it on purpose. |
| `[[eq: LaTeX]]` | Write a new equation inside `fix`, `what`, `replace`, `objectives` or a self-check `q`/`a`. Not in anchors/quotes (an equation is invisible to the matcher). |
| `additions` | `[{anchor, what}]`. Insert `<p>what</p>` **after the paragraph containing `anchor`**. Anchor to `<p>` body text only. |
| `objectives` | 3–4 verb-first outcomes for the "What you'll be able to do" box (Explain/Describe/Compare/Summarise/Evaluate). Only outcomes the page actually delivers. |
| `self_checks` | Exactly 3 `{q, a}`. Test the page's **core concepts**; write correct, verified answers. |
| `selfcheck_before` | Optional heading text: put the self-checks just before that heading (for pages with no closing "Summary"; the default is before the last `<h2>Summary</h2>`). |
| `unwrap_lexicon` | `["A/glossary-path"]` → remove a specific broken glossary link, keep the word. |
| `unwrap_links` | `["substr-of-dead-href"]` → strip a dead external `<a>` (from the link-rot audit), keep the text. |

**Anchor rules** (see the main README "Anchor gotchas"): author from the real HTML with tags stripped
to nothing (not a `.txt` digest); additions/refs anchor to `<p>` body text unique to the page; ref
anchors must use the post-`uk_spelling` spelling; a phrase that also appears in a figure caption
collides — pick a unique one.

## 2. build — `_work/<slug>/build_<key>.json`  ([build.example.json](build.example.json))

The hero + figures.

- `live` — the basename of the page's file in `_live-html/<slug>/` (the full-page source).
- `hero` — `module` (kicker, e.g. "Weeks 5 & 6"), `section`, `title`, `hook` (one sentence), `url`
  (a **PD/CC** image — heroes are CSS backgrounds and cannot be self-host placeholders), `credit`,
  `bg_pos` (`center`, or `center 80%` to bias a wide crop toward where the subject sits), and optional
  `keep_top_figure` (`true` keeps the page's original first figure under the hero instead of replacing
  it; the build prints which figure it replaced either way).
- `hero_mode` (optional) — pins where the hero goes on the **full page**: `"title+figure"` (replaces
  the opening title and the figure under it), `"title"` (replaces a title heading that has no figure)
  or `"prepend"` (goes above the page). Without it, the full-page build stops if the live HTML would
  get a different placement from the export the mockup/redline show; set it once you've checked.
- `figures[]` — each:
  - `mode`: `after` (insert after the paragraph containing `anchor`; add `"is_heading": true` to
    insert right after the heading whose text is `anchor`) · `replace_figure` (swap an existing
    `<figure>` located by unique `old_marker` caption text) · `replace_img` (swap a bare
    `<p><img …OLD…></p>` located by `old_src`, a substring of the old image tag, e.g. `files/1234`,
    which matches both the export and the live HTML) · `replace_after_heading` (swap the `nth`
    `<figure>` after the heading whose text is `anchor`; `nth` defaults to 1).
  - `hotlinkable`: `true` (PD/CC → hotlink `url` in both outputs) · `false` (copyright → self-host:
    full-page emits `REPLACE_AFTER_UPLOAD`, mockup uses `../new-images/<filename>`).
  - `filename` (for the local copy / mockup), `url`, `alt` (real description), `caption`, `credit`.

## 3. refs — `_work/<slug>/refs/<key>.json`  ([refs.example.json](refs.example.json))

The references, attached by `attach_refs.py`.

- `refs[]` — each: `fact_id` (slug), `anchor` (short exact phrase in the FINAL text where the `[n]`
  marker attaches — must be unique and present after the build), `url` (`https://doi.org/<doi>`),
  `citation` (ApJ style `Surname, F. I., et al. YYYY, Journal, Volume, Page`), `doi`, `is_paper`.
  Optional: `label` (plain text used when there is no `citation`), `include: false` (keep the entry
  but don't attach it), `resolves: false` (the URL failed a link check: dropped, except jpl.nasa.gov
  pages, which block automated checks but open in a browser).
- Order the file by first appearance so markers ascend down the page (or reorder after building — see
  the README loop). `attach_refs.py` dedupes repeated URLs to one number and merges the list under the
  page's existing References heading.

---

## 4. image list for `fetch_images.py` (optional) — `_work/<slug>/images/<key>.json`

Only needed if you want local, optimised copies of a page's images (backups, or files to self-host):
`{"hero": {"filename", "direct_url"}, "images": [{"index", "filename", "direct_url"}, ...]}`.
`python3 scripts/fetch_images.py <mod>` downloads each to `new-images/` as a ≤1400 px JPEG (macOS `sips`).

## The MODULES registry (in `scripts/build_lib.py`)

One row per module: `"1": {"slug": "module-1", "deliver": "Module-1-Intro"}`. Optional
`"light_touch": ["page-slug", ...]` lists overview/reflection pages that get light-touch edits only (no
hero/box/checks, so they are not built by the engine); `progress.py` lists them but doesn't count them.

## Other templates here

- [live-html-HOW-TO.md](live-html-HOW-TO.md) — drop-zone instructions (put one copy at `_live-html/HOW-TO.md`).
- [_PASTE-HERE.template.md](_PASTE-HERE.template.md) — the per-module filename ↔ Canvas-page map (one
  copy per module folder).
- [features.html](features.html) — the exact HTML + colours the engine emits for the hero, box,
  self-checks, figures and references (reference only; the engine writes these for you).
