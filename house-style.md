# House style — the hard rules

These bind every page. The engine enforces some automatically (dashes, spelling, inline styling);
the rest you enforce in the content you write. Before pasting, **`python3 scripts/gate.py <module>`**
mechanically re-checks the enforceable ones (dashes, course-ids, tag balance, duplicate ids, footnote
marker↔list bijection, alt-text quality, mixed-content srcs, relics) and exits non-zero on any breach —
see the README's "Known pitfalls (why the gate exists)".

## The editorial contract
- **Keep ALL original content and section order.** Correct dated facts *invisibly* and minimally,
  within the existing sentences. Add a new sub-section only when genuinely new material has no home.
- **No "update" flags.** Never write "Since 2018", "recently discovered", "NEW", "as of this update".
  A reader should not be able to tell which sentence is original and which is modernised.
- **Every content page adds three things:** a hero header, a "What you'll be able to do" box (3-4
  verb-first outcomes), and three self-check questions on the page's **core concepts** (not just the
  new material). Overview/reflection pages get light-touch fixes only.

## Language
- **British / Australian spelling.** (`colour`, `sulphur`, `metre`, `analyse`, `civilisation`,
  `vapour`, `favour`, `-ise` endings.) The `uk_spelling` flag converts a curated set automatically in
  text only (never inside tags/attributes, URLs, `<code>`/`<pre>`, or a References section, whose
  cited titles keep their published spelling); extend `_UK_BOTH` / `_UK_LOWER` in `build_lib.py` for
  new cases. Words whose capitalised US form also names things (Goddard Space Flight *Center*, World
  Health *Organization*) go in `_UK_LOWER`: only the lower-case form is converted and the build prints
  any capitalised one it left alone. Matching is whole-word, so `diameter`/`parameter` are never touched.
- **No em (—) or en (–) dashes** anywhere in course text. Use commas, parentheses, colons, or split
  the sentence. Plain hyphens in compounds ("near-Earth", "water-rock") are fine. The engine converts
  what is left: a dash between numbers becomes " to " (a range); a dash before a number, or in a short
  superscript (an exponent or charge), becomes a minus sign; an unspaced en dash in a compound name
  becomes a hyphen ("Hertzsprung-Russell"); any other dash becomes a comma. Dashes inside URLs are kept
  (percent-encoded). The build asserts no dash survives, in any spelling.
- **Semantic emphasis:** `<strong>` / `<em>`, never style-based bold (Canvas strips inline
  `font-weight` on `<summary>`, so self-check questions must use `<strong>`).
- Friendly-but-rigorous teaching voice; define jargon; explain *why*, not just *what*.

## References (the credibility gate)
- **Every new fact is fetched-and-quoted before it ships.** A run of independent agents confirms each
  claim against an authoritative source and copies the line that supports it. Anything unverifiable is
  **softened or dropped, never faked.** A fabricated or wrong citation is the single biggest risk.
- **Cite the primary paper where one exists**, in **ApJ style**:
  `Surname, F. I., et al. YYYY, Journal, Volume, Page`, linked to its **DOI**. Spell journals
  consistently. Keep an authoritative web citation only where there is genuinely no paper
  (mission-overview facts, live catalogue counts, spacecraft status).
- **Verify every DOI yourself** against `https://api.crossref.org/works/<doi>` (it returns the real
  title + authors). Never invent a DOI, author, volume or page.
- Number references per page in order of **first appearance**; reuse a number for a repeated source.
  Merge the new list into the page's existing bibliography, don't clobber it.

## Images
- **Best teaching image regardless of licence** (course is behind a login). **PD/CC → hotlink;
  copyright → self-host** (`REPLACE_AFTER_UPLOAD` placeholder, upload to Canvas Files, never hotlink
  copyright). **Heroes must be PD/CC.**
- **Real `alt` text on every new image.** Uniform sizing (the engine caps `max-height: 400px`).
  Attribution mandatory: credit + source + licence in `new-images/credits.csv`.
- **Retained (inherited) images are NOT described automatically.** The build carries their original
  (often empty) `alt` through unchanged; `gate.py` only *warns* about informative images with empty
  alt. **Writing alt text for retained images is a separate, opt-in pass that runs only when you
  explicitly ask for it** — it is never done silently as part of a normal build. (Doing it well means
  viewing each real image, e.g. from the offline export's `viewer/files/`, and describing the content:
  equations in words, data tables/plots by their values/axes, diagrams by their labelled parts.)
- Don't over-image: 3-5 strong new figures per page beats a dozen. The verified *text* is the value.

## Equations
- **Display equations are Canvas equation images**, written from LaTeX exactly as the Canvas editor
  writes them and verified against Canvas's renderer before shipping (`equations.py verify`). Pictures
  of equations (the old CMS's `teximage` bitmaps) are converted from an explicit, reviewed `equations`
  list; their files no longer load.
- **An equation alone on its line is centred** (`<p style="text-align: center;">`, as Canvas's *Align
  Center* writes it); one inside a sentence stays inline. The toolkit does this for you.
- **Inline symbols in running prose stay as text**, with `<sub>`/`<sup>` (M<sub>Earth</sub>, 10<sup>8</sup>).
  A picture of a single symbol (`~`, `|`, `[`, `]`, drawn as pictures because the old CMS treated them as
  markup) is replaced by the typed character (an `equations` entry with `"text"`); symbols outside ASCII
  are written as entities (`&times;`, `&alpha;`).
- **Write the LaTeX so it reads right**:
  - a space between a number and its unit (`1\,{\rm AU}`, not `1 {\rm AU}`, which renders "1AU");
  - prescripts on the symbol they belong to (`{}^{4}He`, never `\rightarrow ^{4}He`, which puts the 4 on
    the arrow);
  - reactions that balance.

  `equations.py sweep` and the gate flag all three.
- **Every equation is checked before it ships**: two independent equation checkers (prompt 2) compare
  it with the old picture and check the science, and `equations.py approve` records their sign-off. The
  gate refuses an equation without one.
- **Never ship raw LaTeX as an image's alt text.** A Canvas equation image's `alt` is `LaTeX: ...`, which
  Canvas itself writes and pairs with `data-equation-content`; the gate checks the two agree.
- New equations in spec text: `[[eq: LaTeX]]`, with every backslash doubled in JSON.

## Canvas facts to respect
- **Self-closed tags:** `<img … />`, `<br />`, `<hr />`.
- **Canvas keeps:** inline `style`, `<details>/<summary>`, `<strong>`, `<em>`, tables.
  **Canvas strips:** `<style>` blocks and `<script>` — so **all styling must be inline on the
  element** (a mockup's `<style>` polish will not survive the paste).
- **Preserve glossary links.** If your course uses `<a class="lexicon-term" …>` glossary links (or
  similar), keep every one and match the pattern for new term links. An `outdated` fix carries a link
  in its quote over automatically when the fix mentions the linked word as often as the quote does
  (the same mention keeps the link); otherwise the build refuses and prints the link HTML to include
  (`drop_links: true` drops it deliberately).
- **Keep the page-title `<h2>`'s `id`** (e.g. `id="1"`) so in-page anchors don't break. The hero
  carries the id of the heading it replaces automatically.
- Live HTML uses entities (`&rsquo; &deg; &ndash;`) where the export uses Unicode; the anchor matcher
  normalises both, but author anchors from the real HTML (tags stripped), not a text digest.

## Scope
- Modernise the shared **learning content**. Leave assessment/project wording alone unless asked
  (especially in co-coded units where only assessment differs by course code).
