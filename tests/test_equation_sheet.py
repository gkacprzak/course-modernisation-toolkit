"""The equation sheets: the shared renderer, the module sheet (equations.py review/approve), the redline's
links to it, and the quick-fix mode for a whole course (equations.py fixsheet / check-pasted), run on the
small export in tests/fixtures/export."""
import hashlib, json, os, re, shutil, tempfile, unittest
from util import B, HERE, Project, TEST_CANVAS_HOST, quiet
import build_page, build_redline as R, equation_fix as F, equation_sheet as S, equations as E

EXPORT = os.path.join(HERE, "fixtures", "export", "viewer", "course-data.js")
CLOUDS, GRAVITY = "clouds-and-isotopes", "gravity-and-orbits"
TRANSCRIBED = r"{}^2H + p \rightarrow {}^3He + \gamma"
C14_FIXED = r"\displaystyle {}^{14} \rm{C} \rightarrow {}^{14} \rm{N} + \rm{e}^{-} + \bar{\nu}_e"


def svg(url):
    return 200, "image/svg+xml", b"<svg></svg>"


def card(key="p/tex/aaaa0000", **kw):
    c = dict(key=key, num=1, tag="broken", tag_label="Broken: fix", context=("before", "after"), old_label="Old",
             old_html="<code>$x$</code>", new_label="New", new_html="<img>", verified="ok", latex="a < b & c",
             snippet=B.eq_tag("a < b & c", "fullpage"), lint=[])
    c.update(kw)
    return c


class Renderer(unittest.TestCase):
    def test_escaping_anchors_and_modes(self):
        page = [dict(title="P", key="p", cards=[card()])]
        review = S.render("Sheet", "", page, "review")
        fix = S.render("Sheet", "", page, "fix")
        self.assertIn("a &lt; b &amp; c", review)
        self.assertIn('id="eq-p-tex-aaaa0000"', review)
        self.assertNotIn("Copy LaTeX", review)
        self.assertNotIn('type="checkbox" data-card', review)
        self.assertIn("Copy LaTeX", fix)
        self.assertIn('data-card="p/tex/aaaa0000"', fix)
        self.assertIn("not yet recorded", review)                             # the review record, review mode only

    def test_keys_must_be_unique(self):
        with self.assertRaises(AssertionError):
            S.render("S", "", [dict(title="P", key="p", cards=[card(), card()])], "fix")


class FixSheet(unittest.TestCase):
    def setUp(self):
        self.out = os.path.realpath(tempfile.mkdtemp(prefix="cmt-fix-"))
        with open(EXPORT, "rb") as f:
            self.export_sha = hashlib.sha1(f.read()).hexdigest()

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)
        with open(EXPORT, "rb") as f:
            self.assertEqual(hashlib.sha1(f.read()).hexdigest(), self.export_sha)    # the export is read only

    def run_fix(self, verify=False, fetch=None):
        return quiet(F.fixsheet, EXPORT, self.out, verify, fetch)

    def decisions(self):
        return B.load_json(os.path.join(self.out, "decisions.json"))

    def edit(self, fn):
        d = self.decisions(); fn(d)
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def sheet(self):
        return B.read_text(os.path.join(self.out, "index.html"))

    def decide_all(self, d):
        d["pictures"]["tex/cbf878a2"]["confirmed"] = True
        d["pictures"]["files/1008"].update(latex=TRANSCRIBED, confirmed=True)
        d["pictures"]["files/1009"].update(latex=C14_FIXED, why="the electron antineutrino added")
        d["sentences"] = [{"page": "Clouds and Isotopes", "near": "files/1009", "label": "The wavelength",
                           "find": "between 240 and 320 nm", "replace": "shorter than about 240 nm"}]

    def test_first_run_drafts_every_decision(self):
        rc, out = self.run_fix()
        self.assertEqual(rc, 1, out)                                           # two pictures need a person
        p = self.decisions()["pictures"]
        self.assertEqual(sorted(p), ["files/1007", "files/1008", "files/1009", "tex/afbd4f2c", "tex/cbf878a2",
                                     "tex/e02a41ee", "tex/f6d69be4"])           # the banner is not an equation
        self.assertEqual(p["tex/e02a41ee"], {"text": "|"})
        self.assertEqual(p["tex/f6d69be4"], {"text": "~"})
        self.assertIn("suggested repair", p["tex/cbf878a2"]["_check"])
        self.assertEqual(p["files/1008"]["latex"], "")
        self.assertIn("Pictures/a748f001b796dfc35837e2429a5b5d7a05e6f880.png", p["files/1008"]["_check"])
        for rel in ("index.html", "worksheet.md", f"pages/{CLOUDS}/today.html", f"pages/{CLOUDS}/after.html",
                    f"pages/{GRAVITY}/changes.html"):
            self.assertTrue(os.path.exists(os.path.join(self.out, rel)), rel)
        sheet = self.sheet()
        self.assertEqual(sheet.count('class="tag needs"'), 2)
        self.assertIn("2 symbol pictures in this paragraph", sheet)
        self.assertIn("AJ1|gi|22", sheet)                                      # the whole corrected line, to copy
        self.assertIn("Course banner", sheet)                                  # listed under "Leave alone"
        self.assertNotIn("files/1008", B.read_text(os.path.join(self.out, "worksheet.md")))   # no LaTeX yet

    def test_decisions_are_kept_and_applied(self):
        self.run_fix()
        self.edit(self.decide_all)
        d = self.decisions()
        d["verdicts"][f"{CLOUDS}/files/1007"] = {"verdict": "OK", "note": "matches the picture"}
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
        rc, out = self.run_fix()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.decisions()["pictures"]["files/1009"]["latex"], C14_FIXED)     # kept on the rerun
        sheet = self.sheet()
        self.assertNotIn('class="tag needs"', sheet)
        self.assertIn("Fix: the equation changes", sheet)                      # 1009: a content fix
        self.assertIn("Optional: still displays", sheet)                       # 1007
        self.assertIn("Alt text damaged:", sheet)                              # 1008, transcribed
        self.assertIn("matches the picture", sheet)
        self.assertIn("shorter than about 240 nm", sheet)
        after = B.read_text(os.path.join(self.out, "pages", CLOUDS, "after.html"))
        self.assertIn("shorter than about 240 nm", after)
        self.assertIn("%255Cbar%257B%255Cnu%257D_e", after)                   # the antineutrino, URL-encoded twice
        changes = B.read_text(os.path.join(self.out, "pages", CLOUDS, "changes.html"))
        self.assertIn("<ins>", changes)
        sheet_ws = B.read_text(os.path.join(self.out, "worksheet.md"))
        self.assertIn(f"- **Key:** `{CLOUDS}/files/1008`", sheet_ws)
        self.assertIn("sheet card", sheet_ws)

    def test_skip_and_a_sentence_that_is_not_on_the_page(self):
        self.run_fix()
        def fn(d):
            self.decide_all(d)
            d["pictures"]["files/1007"]["skip"] = True
            d["sentences"].append({"page": "Clouds and Isotopes", "find": "words that are not there", "replace": "x"})
        self.edit(fn)
        rc, out = self.run_fix()
        self.assertEqual(rc, 1, out)
        sheet = self.sheet()
        self.assertIn("Left as they are", sheet)
        self.assertIn("occur 0 times", sheet)
        self.assertNotIn(f'id="eq-{CLOUDS}-files-1007"', sheet)

    def test_a_typo_in_the_decisions_is_never_saved_over(self):
        self.run_fix()
        self.edit(self.decide_all)
        path = os.path.join(self.out, "decisions.json")
        good = B.read_text(path)
        for broken, why in ((good.replace('"pictures": {', '"pictures": {,', 1), "is not valid JSON: Expecting"),
                            ("[]", "must hold one JSON object"),
                            ('{"pictures": []}', '"pictures" in'),
                            ("", "is not valid JSON"),                   # emptied by mistake
                            (good.replace('"pictures": {', '"pictures": {"files/1008": {"latex": "MINE"}, ', 1),
                             '"files/1008" appears twice'),             # added again instead of edited
                            ('{"pictures": {"files/1008": "x"}}', 'the picture "files/1008"'),
                            ('{"pictures": {"files/1008": {"latex": 3}}}', '"latex" of the picture'),
                            ('{"sentences": ["x"]}', "sentence edit 1"),
                            ('{"verdicts": {"k": "OK"}}', 'the verdict for "k"')):
            with open(path, "w", encoding="utf-8") as f:
                f.write(broken)
            for fn in (lambda: F.fixsheet(EXPORT, self.out, False), lambda: F.check_pasted(self.out)):
                rc, out = quiet(fn)
                self.assertEqual(rc, 2, out)
                self.assertIn(why, out)
                self.assertIn("nothing was changed", out)
                self.assertEqual(B.read_text(path), broken)                    # left exactly as it was
        with open(path, "w", encoding="utf-8-sig") as f:                       # saved with a byte-order mark
            f.write(good)
        self.assertEqual(self.run_fix()[0], 0)

    def test_verification_and_a_failure(self):
        self.run_fix()
        self.edit(self.decide_all)
        rc, out = self.run_fix(verify=True, fetch=svg)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.out, "_work", "equations_verified.json")))
        self.assertIn("renders in Canvas", self.sheet())
        os.remove(os.path.join(self.out, "_work", "equations_verified.json"))
        rc, out = self.run_fix(verify=True, fetch=lambda url: (422, "text/html", b""))
        self.assertEqual(rc, 1)
        self.assertIn("Canvas could not render it", self.sheet())


class CheckPasted(unittest.TestCase):
    """A page fixed in Canvas, copied back out (its HTML editor) and checked against the sheet."""
    def setUp(self):
        self.out = os.path.realpath(tempfile.mkdtemp(prefix="cmt-paste-"))
        quiet(F.fixsheet, EXPORT, self.out, False)
        d = B.load_json(os.path.join(self.out, "decisions.json"))
        FixSheet.decide_all(None, d)
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
        quiet(F.fixsheet, EXPORT, self.out, False)
        raw = B.read_text(EXPORT)
        pages = json.loads(raw[raw.index("{"):].rstrip().rstrip(";"))["modules"][0]["items"]
        self.clouds = next(p["content"] for p in pages if p["title"] == "Clouds and Isotopes")

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)

    def paste(self, html_):
        os.makedirs(os.path.join(self.out, "pasted"), exist_ok=True)
        with open(os.path.join(self.out, "pasted", f"{CLOUDS}.html"), "w", encoding="utf-8") as f:
            f.write(html_)
        return quiet(F.check_pasted, self.out)

    def fixed(self, latex=C14_FIXED, sentence=True):
        """The clouds page as Canvas would hold it after the fix: the 1009 picture replaced (Canvas's own
        relative src), the optional 1007 left as a picture, 1008 converted, the sentence edited."""
        c = self.clouds
        for loc, x in (("files/1009", latex), ("files/1008", TRANSCRIBED)):
            m = next(m for m in B.IMG_TAG.finditer(c) if loc in m.group(0))
            c = c[:m.start()] + B.eq_tag(x, "fullpage") + c[m.end():]
        return c.replace("between 240 and 320 nm", "shorter than about 240 nm") if sentence else c

    def test_a_correctly_fixed_page_passes(self):
        rc, out = self.paste(self.fixed())
        self.assertEqual(rc, 0, out)
        self.assertIn("an equation on its own line is not centred", out)       # a note, not a problem
        centred = self.fixed().replace("<p><img class=\"equation_image\"", "<p style=\"text-align: center;\"><img class=\"equation_image\"")
        rc, out = self.paste(centred)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("not centred", out)
        self.assertIn("(optional)", out)                                       # 1007 is still a picture: allowed
        res = B.load_json(os.path.join(self.out, "pasted-check.json"))[CLOUDS]
        self.assertTrue(res["ok"])
        self.assertIn("Checked after pasting", B.read_text(os.path.join(self.out, "index.html")))

    def test_problems_are_reported(self):
        rc, out = self.paste(self.fixed(latex=r"\displaystyle {}^{14} \rm{C} \rightarrow {}^{14} \rm{N} + \rm{e}^{-}",
                                        sentence=False))
        self.assertEqual(rc, 1)
        self.assertIn("missing equation", out)
        self.assertIn("an equation not on the sheet", out)
        self.assertIn("the sentence edit is not made", out)
        rc, out = self.paste(self.clouds)                                      # nothing fixed at all
        self.assertIn("the picture files/1009 is still on the page", out)

    def test_symbols_deleted_but_not_typed_are_caught(self):
        raw = B.read_text(EXPORT)
        pages = json.loads(raw[raw.index("{"):].rstrip().rstrip(";"))["modules"][0]["items"]
        gravity = next(p["content"] for p in pages if p["title"] == "Gravity and Orbits")
        d = B.load_json(os.path.join(self.out, "decisions.json"))
        def fixed(sym):
            c = gravity
            for m in reversed(list(B.IMG_TAG.finditer(c))):
                a = B.img_attrs(m.group(0))
                loc = B.img_locator(a)
                if loc in ("tex/e02a41ee", "tex/f6d69be4"):
                    rep = d["pictures"][loc]["text"] if sym else ""
                elif loc.startswith("tex/"):
                    rep = B.eq_tag(B.clean_latex(d["pictures"][loc]["latex"], "spec")[0], "fullpage")
                else:
                    continue
                c = c[:m.start()] + rep + c[m.end():]
            return c
        os.makedirs(os.path.join(self.out, "pasted"), exist_ok=True)
        path = os.path.join(self.out, "pasted", f"{GRAVITY}.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(fixed(sym=True))
        rc, out = quiet(F.check_pasted, self.out, path)
        self.assertEqual(rc, 0, out)
        with open(path, "w", encoding="utf-8") as f:
            f.write(fixed(sym=False))
        rc, out = quiet(F.check_pasted, self.out, path)
        self.assertEqual(rc, 1)
        self.assertIn("typed symbol(s) not found: | (after", out)
        self.assertIn("typed symbol(s) not found: ~ (after", out)
        self.assertIn('~ (after "e cold (")', out)

    def test_a_working_picture_beside_a_sentence_edit_may_stay(self):
        d = B.load_json(os.path.join(self.out, "decisions.json"))
        d["sentences"][0]["near"] = "files/1007"
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
        quiet(F.fixsheet, EXPORT, self.out, False)
        rc, out = self.paste(self.fixed())
        self.assertEqual(rc, 0, out)
        self.assertIn("files/1007 is still on the page (optional)", out)

    def test_a_file_named_after_no_page(self):
        os.makedirs(os.path.join(self.out, "pasted"))
        with open(os.path.join(self.out, "pasted", "nonsense.html"), "w") as f:
            f.write("<p>x</p>")
        rc, out = quiet(F.check_pasted, self.out)
        self.assertEqual(rc, 1)
        self.assertIn("no page with that name", out)


class AnotherCanvas(unittest.TestCase):
    """Quick-fix mode at a university whose Canvas is not the one in build_lib.py: Canvas saves each
    equation's address in full, so a page copied out of it names its own host (found checking the 1.2 page)."""
    HOST = "school.instructure.com"

    def setUp(self):
        self.t = CheckPasted(); self.t.setUp()                                  # a sheet made without --host

    def tearDown(self):
        self.t.tearDown()
        self.assertEqual(B.CANVAS_HOST, TEST_CANVAS_HOST)                     # put back after each command

    def here(self, c, host=HOST):
        return c.replace('src="/equation_images/', f'src="https://{host}/equation_images/')

    def test_check_pasted_names_the_host(self):
        rc, out = self.t.paste(self.here(self.t.fixed()))
        self.assertEqual(rc, 1)
        self.assertIn(f"2 equation(s) point at {self.HOST}, not {TEST_CANVAS_HOST}: if {self.HOST} is your "
                      f"Canvas, run fixsheet again with --host {self.HOST}", out)
        self.assertNotIn("inconsistent", out)
        rc, out = quiet(F.check_pasted, self.t.out, host=self.HOST)            # for this check only
        self.assertEqual(rc, 0, out)
        self.assertNotIn("host", B.load_json(os.path.join(self.t.out, "decisions.json")))
        rc, out = self.t.paste(self.here(self.t.fixed(), "School.Instructure.COM"))   # host names ignore case
        self.assertEqual(quiet(F.check_pasted, self.t.out, host=self.HOST)[0], 0)

    def test_another_fault_is_still_named(self):
        wrong = self.here(self.t.fixed()).replace("%255Cbar%257B%255Cnu%257D_e", "%255Cnu")   # src and LaTeX disagree
        rc, out = self.t.paste(wrong)
        self.assertEqual(rc, 1)
        self.assertIn("2 equation(s) point at", out)
        self.assertIn("an equation tag is inconsistent: src does not encode the same LaTeX", out)

    def test_fixsheet_keeps_a_host_given_to_it(self):
        out_dir = os.path.realpath(tempfile.mkdtemp(prefix="cmt-host-"))
        urls = []
        try:
            rc, out = quiet(F.fixsheet, EXPORT, out_dir, False)
            self.assertIn(f"Canvas: {TEST_CANVAS_HOST} (CANVAS_HOST in build_lib.py", out)
            self.assertNotIn("host", B.load_json(os.path.join(out_dir, "decisions.json")))   # the default is not kept
            rc, out = quiet(F.fixsheet, EXPORT, out_dir, True, lambda url: urls.append(url) or svg(url),
                            host=f"HTTPS://School.Instructure.com/courses/12/pages/x?a=1")   # copied from the browser
            self.assertIn(f"Canvas: {self.HOST} (--host)", out)
            self.assertTrue(urls and all(u.startswith(f"https://{self.HOST}/equation_images/") for u in urls), urls)
            self.assertEqual(B.load_json(os.path.join(out_dir, "decisions.json"))["host"], self.HOST)
            self.assertIn(f'src="https://{self.HOST}/equation_images/', B.read_text(os.path.join(out_dir, "index.html")))
            rc, out = quiet(F.fixsheet, EXPORT, out_dir, False)
            self.assertIn(f"Canvas: {self.HOST} (decisions.json)", out)        # kept for the next run
            self.assertEqual(B.load_json(os.path.join(out_dir, "_work", "equations_verified.json"))["host"], self.HOST)
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)

    def test_a_bad_host_is_refused(self):
        self.assertEqual([F.host_of(x) for x in ("school.instructure.com#x", "my canvas", "", "https://", 123, True)],
                         [self.HOST, None, None, None, None, None])
        rc, out = quiet(F.fixsheet, EXPORT, self.t.out, False, host="my canvas")
        self.assertEqual(rc, 2)
        self.assertIn("--host takes your Canvas's host", out)
        def kept(host):                                                         # decisions.json edited by hand
            d = B.load_json(os.path.join(self.t.out, "decisions.json"))
            d["host"] = host
            with open(os.path.join(self.t.out, "decisions.json"), "w", encoding="utf-8") as f:
                json.dump(d, f)
        kept("https://School.instructure.com/")                                 # a whole address: its host is used
        rc, out = quiet(F.fixsheet, EXPORT, self.t.out, False)
        self.assertIn(f"Canvas: {self.HOST} (decisions.json)", out)
        kept("my canvas")
        for fn in (lambda: F.fixsheet(EXPORT, self.t.out, False, out=print), lambda: F.check_pasted(self.t.out)):
            rc, out = quiet(fn)
            self.assertEqual(rc, 2)
            self.assertIn('the "host" in decisions.json is not a Canvas host', out)
        rc, out = quiet(E.main, ["verify", "1", "--host", self.HOST])
        self.assertEqual(rc, 2)
        self.assertIn("a project sets CANVAS_HOST", out)
        rc, out = quiet(E.main, ["fixsheet", EXPORT, "--out", self.t.out, "--host"])
        self.assertEqual(rc, 2)
        self.assertIn("--host needs your Canvas's host", out)


class ReviewFixes(unittest.TestCase):
    """What the independent review of the first toolkit-made sheets found (its report was kept outside the release)."""
    def setUp(self):
        self.t = FixSheet(); self.t.setUp()
        self.t.run_fix()
        self.t.edit(self.t.decide_all)
        self.t.run_fix()

    def tearDown(self):
        self.t.tearDown()

    def test_rendering_only_fix_keeps_a_working_picture_optional(self):
        self.t.edit(lambda d: d["pictures"]["files/1007"].update(latex=r"M_{\rm Jeans} \propto \sqrt{\frac{T^3}{\rho}}",
                                                                   why="Jeans set upright"))
        self.t.run_fix()
        sheet = self.t.sheet()
        card = sheet[sheet.index(f'id="eq-{CLOUDS}-files-1007"'):]
        card = card[:card.index('<div class="card')] if '<div class="card' in card else card
        self.assertIn("Optional: still displays", card)
        self.assertIn("how it is drawn, not what it says", card)
        self.t.edit(lambda d: d["pictures"]["files/1007"].update(content=True))
        self.t.run_fix()
        self.assertEqual(self.t.sheet().count("Fix: the equation changes"), 2)         # 1007 now, and 1009

    def test_unverifiable_equations_fail_the_run(self):
        def offline(url):
            raise OSError("no network")
        rc, out = self.t.run_fix(verify=True, fetch=offline)
        self.assertEqual(rc, 1)
        self.assertIn("could not be verified", out)
        rc, out = self.t.run_fix()                                              # --no-verify: drafting offline
        self.assertEqual(rc, 0, out)
        self.assertIn("not verified (--no-verify)", out)
        self.assertIn("without a checkers' verdict", out)

    def test_sentence_edits_by_slug_and_without_markup(self):
        def fn(d):
            d["sentences"] = [{"page": CLOUDS, "find": "between 240 and 320 nm", "replace": "shorter than about 240 nm"},
                              {"page": "Clouds and Isotopes", "find": "<p>Carbon-14", "replace": "x"}]
        self.t.edit(fn)
        rc, out = self.t.run_fix()
        self.assertEqual(rc, 1)
        sheet = self.t.sheet()
        self.assertIn("plain text, with no markup", sheet)
        self.assertIn("shorter than about 240 nm", B.read_text(os.path.join(self.t.out, "pages", CLOUDS, "after.html")))

    def test_cards_say_where_they_are_and_name_symbol_codes(self):
        sheet = self.t.sheet()
        self.assertIn("Equation 1 of 2 on this page", sheet)                    # gravity: two equations
        self.assertIn("<code>tex/e02a41ee</code> &times;2", sheet)
        self.assertIn("1 symbol picture in this paragraph. Replace it with", sheet)
        self.assertIn("+ 1 text edit", sheet)
        self.assertIn("Optional: check a page after fixing it", sheet)

    def test_braces_that_group_are_content(self):
        same = [(r"4 {}^1H \rightarrow {}^4He", r"4\,{}^{1}\!H \rightarrow {}^{4}\!He"),
                (r"M_{Jeans}", r"M_{\rm Jeans}"), (r"H^+ + 2e^+", r"H^{+} + 2e^{+}")]
        differ = [(r"\sqrt{2GM/R}", r"\sqrt{2GM}/R"), (r"x^{2y}", r"x^{2}y"), (r"\frac{12}{3}", r"\frac{1}{23}"),
                  (r"\sqrt{\nu x}", r"\sqrt{\nu}x"), (r"x^{\alpha y}", r"x^{\alpha}y")]       # a command and a letter
        for a, b in same:
            self.assertEqual(F._signature(a), F._signature(b), (a, b))
        for a, b in differ:
            self.assertNotEqual(F._signature(a), F._signature(b), (a, b))

    def test_a_sentence_on_a_page_with_no_pictures_gets_a_card(self):
        self.t.edit(lambda d: d["sentences"].append({"page": "A page with no equations", "find": "Nothing to see.",
                                                    "replace": "Nothing to see here."}))
        rc, out = self.t.run_fix()
        self.assertEqual(rc, 0, out)
        sheet = self.t.sheet()
        self.assertIn('id="eq-a-page-with-no-equations-sentences"', sheet)
        self.assertIn("Fix: a sentence on this page", sheet)
        self.assertIn("Nothing to see here.", B.read_text(os.path.join(self.t.out, "pages", "a-page-with-no-equations", "after.html")))
        os.makedirs(os.path.join(self.t.out, "pasted"))
        with open(os.path.join(self.t.out, "pasted", "a-page-with-no-equations.html"), "w") as f:
            f.write("<p>Nothing to see.</p>")
        rc, out = quiet(F.check_pasted, self.t.out)
        self.assertIn("the sentence edit is not made", out)

    def test_symbols_next_to_markup_are_checked_one_by_one(self):
        """The real Virial paragraph: four bars around E<sub>grav</sub>. A pasted page with every bar typed but
        another word changed gets a note; one bar missing is reported alone."""
        bar = teximage_like().replace("$ x $", "$ | $")
        html_ = (f"<p>twice the kinetic energy: {bar}E<sub>grav</sub>{bar} = 2E<sub>kin</sub> where it comes "
                 f"from heat. When {bar}E<sub>grav</sub>{bar} &gt; 2E<sub>kin</sub> the core collapses.</p>")
        pg = dict(html=html_)
        items = [it for it in E.scan(html_) if it["kind"] == "symbol"]
        for it, m in zip(items, B.IMG_TAG.finditer(html_)):
            it["start"], it["end"], it["res"] = m.start(), m.end(), {"text": "|", "skip": False, "needs": False}
        block = F.block_of(html_, items[0]["start"], items[0]["end"])
        typed = F._text(F._typed(pg, block, items))
        changed = F._text(F._typed(pg, block, items).replace("where it comes", "where most of it comes"))
        one_gone = F._text(F._typed(pg, block, items[1:]).replace(bar, "", 1))
        wins = F.symbol_windows(pg, block, items)
        self.assertTrue(all(re.search(p_, typed) for _, _, p_ in wins))
        self.assertTrue(all(re.search(p_, changed) for _, _, p_ in wins))
        self.assertEqual([re.search(p_, one_gone) is None for _, _, p_ in wins], [True, False, False, False])

    def test_a_sentence_only_card_needs_no_checkers(self):
        before = re.search(r"(\d+) card\(s\) without a checkers' verdict", self.t.run_fix()[1]).group(1)
        self.t.edit(lambda d: d["sentences"].append({"page": "A page with no equations", "find": "Nothing to see.",
                                                    "replace": "Nothing to see here."}))
        rc, out = self.t.run_fix()
        self.assertIn(f"{before} card(s) without a checkers' verdict", out)                 # not counted
        sheet = self.t.sheet()
        card = sheet[sheet.index('id="eq-a-page-with-no-equations-sentences"'):]
        self.assertNotIn("Equation checkers", card[:card.index("</div>\n") if "</div>\n" in card else 2000][:3000])

    def test_a_note_verdict_counts_as_reviewed(self):
        self.t.edit(lambda d: d["verdicts"].update({f"{CLOUDS}/files/1007": {"verdict": "NOTE", "note": "fine"}}))
        self.t.run_fix()
        ws = B.read_text(os.path.join(self.t.out, "worksheet.md"))
        item = ws[ws.index(f"`{CLOUDS}/files/1007`"):]
        self.assertIn("reviewed: yes", item[:item.index("\n### ") if "\n### " in item else len(item)])

    def test_context_is_plain_text(self):
        page = '<p><a href="x" target="_blank">oxygen</a> forms O3. ' + teximage_like() + ' where the photon has ' \
               '<a href="y">wavelengths&nbsp;</a>between 240 and 320 nm.</p>'
        start = page.index("<img"); end = page.index(">", start) + 1
        before, after = E._context(page, start, end, 600)
        self.assertNotIn("<", before + after); self.assertNotIn('">', before)
        self.assertIn("wavelengths between", after)


def teximage_like():
    return '<img class="teximage" src="http://astronomy.swin.edu.au/cms/sao/files/tex/aaaa0000aaaa0000aaaa.png" alt="$ x $">'


class Centring(unittest.TestCase):
    """An equation alone on its line is centred, as Canvas's Align Center writes it; one in a sentence is not."""
    def test_which_equations_stand_on_their_own_line(self):
        img = '<img class="teximage" src="x" alt="$ x $">'
        cases = [(f"<p>{img}</p>", True), (f"<p><strong>{img}</strong></p>", True), (f"<p>&nbsp;{img} </p>", True),
                 (f"<p>Light travels at {img} metres per second.</p>", False), (f"<p>{img}{img}</p>", False),
                 (f"<div>{img}</div>", False), (f"<p>a</p>{img}", False)]
        for html_, alone in cases:
            m = B.IMG_TAG.search(html_)
            self.assertEqual(bool(B.display_paragraph(html_, m.start(), m.end())), alone, html_)

    def test_centring_keeps_what_the_paragraph_had(self):
        self.assertEqual(B.centred("<p>"), '<p style="text-align: center;">')
        self.assertEqual(B.centred('<p id="18">'), '<p id="18" style="text-align: center;">')
        self.assertEqual(B.centred('<p style="color: red;">'), '<p style="color: red; text-align: center;">')
        self.assertEqual(B.centred('<p style="text-align: left;">'), '<p style="text-align: left;">')   # the author's choice

    def test_the_build_centres_display_equations_only(self):
        page = ('<p><strong><img class="teximage" src="http://astronomy.swin.edu.au/cms/sao/files/tex/aaaa1111aaaa1111.png" '
                'alt="$ x^2 $"></strong></p>\n<p>So <img class="teximage" src="http://astronomy.swin.edu.au/cms/sao/files/tex/'
                'bbbb2222bbbb2222.png" alt="$ y $"> follows.</p>')
        spec = {"equations": [{"img": "tex/aaaa1111", "latex": "x^2"}, {"img": "tex/bbbb2222", "latex": "y"}]}
        c = B.apply_equations(page, spec, "fullpage", B.Plain(), [], [])
        self.assertIn('<p style="text-align: center;"><strong><img class="equation_image"', c)
        self.assertIn("<p>So <img class=\"equation_image\"", c)
        mk = R.Redline()
        red = B.apply_equations(page, spec, "mockup", mk, [], [])
        self.assertEqual(re.sub(B.SENTINEL, "", red), B.apply_equations(page, spec, "mockup", B.Plain(), [], []))
        self.assertIn('<p style="text-align: center;"><strong><span class="eq-old">', mk.render(red))

    def test_quick_fix_cards_and_the_check_after_fixing(self):
        out = os.path.realpath(tempfile.mkdtemp(prefix="cmt-centre-"))
        try:
            quiet(F.fixsheet, EXPORT, out, False)
            sheet = B.read_text(os.path.join(out, "index.html"))
            self.assertIn("centred on its own line", sheet)                     # Jeans, 1008, 1009: own lines
            self.assertIn('&lt;p style=&quot;text-align: center;&quot;&gt;&lt;img class=&quot;equation_image&quot;', sheet)
            self.assertIn("Align Center", sheet)
            kepler = sheet[sheet.index(f'id="eq-{GRAVITY}-tex-afbd4f2c"'):]
            kepler = kepler[:kepler.index('<div class="card', 10)]
            self.assertNotIn("own line", kepler)                                # in a sentence: inline
            after = B.read_text(os.path.join(out, "pages", CLOUDS, "after.html"))
            self.assertIn('<p style="text-align: center;"><img class="equation_image"', after)
        finally:
            shutil.rmtree(out, ignore_errors=True)


class ModuleSheetAndRedline(unittest.TestCase):
    def build(self):
        for mode in ("mockup", "fullpage"):
            rc, out = quiet(build_page.build, "1", "jupiter", mode)
            self.assertEqual(rc, 0, out)

    def test_review_writes_the_module_sheet_with_the_worksheet_keys(self):
        with Project() as p:
            self.build()
            rc, out = quiet(E.review, "1")
            self.assertEqual(rc, 0, out)
            sheet = p.read("Module-1-Test/changes-highlighted/equations.html")
            ws = p.read("_work/module-1/equations-review.md")
            keys = re.findall(r"\*\*Key:\*\* `([^`]+)`", ws)
            self.assertEqual(len(keys), 6)
            for k in keys:
                self.assertIn(f'id="{S.anchor(k)}"', sheet)
            self.assertIn("reviewed by fixture on 2026-12-01", sheet)

    def test_approve_keeps_the_checkers_notes(self):
        with Project() as p:
            self.build()
            os.remove(E.review_path())
            notes = {r"v_{\rm esc} = \sqrt{2 G M/ R}": "both checkers: matches the alt"}
            rc, out = quiet(E.approve, "1", None, "checkers A and B", notes)
            self.assertEqual(rc, 0, out)
            self.assertEqual(E.load_reviews()[r"v_{\rm esc} = \sqrt{2 G M/ R}"]["note"], "both checkers: matches the alt")
            self.assertIn("both checkers: matches the alt", p.read("Module-1-Test/changes-highlighted/equations.html"))

    def test_redline_links_each_conversion_and_marks_warnings(self):
        with Project() as p:
            spec = p.load(p.spec("jupiter"))
            spec["equations"][1]["latex"] = r"c = 3 \times 10^8 {\rm m}"
            p.dump(p.spec("jupiter"), spec)
            rc, out = quiet(R.build_redline, "1", "jupiter")
            self.assertEqual(rc, 0, out)
            h = p.read(p.redline("jupiter"))
            self.assertEqual(h.count('class="eq-link"'), h.count('class="eq-new"'))
            self.assertIn('href="equations.html#eq-module-1-jupiter-tex-13f64252"', h)
            self.assertEqual(h.count('class="eq-warn"'), 1)
            self.assertIn("runs into the unit m", h)


if __name__ == "__main__":
    unittest.main()
