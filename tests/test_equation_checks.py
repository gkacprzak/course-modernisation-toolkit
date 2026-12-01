"""Equations, the finishing round: pictures kept in Canvas, one-symbol pictures typed as text, alts the
old CMS cut off, the automatic LaTeX checks (lint and reaction balance), and the recorded review.
Real cases come from two real courses."""
import os, tempfile, unittest
from util import B, Project, quiet
import build_page, gate, equations as E
from build_redline import Redline
from test_equations import teximage

API = "https://swinburne.instructure.com/api/v1/courses/12345/files/"
# real pictures kept in a course's files: the export's form, and Canvas's live form
EXPORT_PIC = ('<img src="viewer/files/Pictures/15e3d98efa87479229dda37260d88f08d0e5e0d7.png?canvas_download=1&amp;'
              'canvas_qs_wrap=1" alt="$ M_{Jeans} \\propto \\sqrt{\\frac{T^3}{\\rho}} $" '
              f'data-api-endpoint="{API}16956806" data-api-returntype="File" loading="lazy">')
LIVE_PIC = ('<img src="https://swinburne.instructure.com/courses/12345/files/16956806/preview" '
            'alt="$ M_{Jeans} \\propto \\sqrt{\\frac{T^3}{\\rho}} $" '
            f'data-api-endpoint="{API}16956806" data-api-returntype="File" loading="lazy">')
# the two alts the old CMS cut off at the quote of a <sup style="..."> it wrote into them
CUT_OFF = [
    ('<img src="viewer/files/Pictures/a748f001b796dfc35837e2429a5b5d7a05e6f880.png?canvas_download=1&amp;'
     f'canvas_qs_wrap=1" alt="$  {{<sup style=" data-api-endpoint="{API}16956808" data-api-returntype="File" '
     'loading="lazy">'),
    ('<img src="viewer/files/Pictures/8499085d18f9922b68547c6a1ba98db5db1a40d3.png?canvas_download=1&amp;'
     f'canvas_qs_wrap=1" alt="$ 4 {{<sup style=" data-api-endpoint="{API}16956811" data-api-returntype="File" '
     'loading="lazy">'),
]
# the real one-symbol pictures (alt, sha, width, height), with the text that replaces each
SYMBOLS = [
    ("$ \\sim $", "f6d69be465270ef9e8c46597184046ef9d6965ba", 15, 6, "~"),
    ("$ \\mid $", "e02a41eef51b2470d95ccda67af705d6e3c92ec1", 1, 22, "|"),
    ("$ | $", "960978ce83db8f0ce3e61030d71cb7ea744d46e4", 1, 22, "|"),
    ("$ [ $", "b5d074c48539b595f12aa783b3284f8c4065c494", 3, 22, "["),
    ("$ ] $", "9b105c46dcc924d85ba1bf76239cf341acfa76d1", 3, 22, "]"),
]
# every reaction in the two courses, as they will ship (all balance)
REACTIONS = [
    r"6{}^1\!H^+ \to\ {}^4\!He^{++}+ 2 {}^1\!H^{+} + 2e^+ + 2\nu + 2\gamma",
    r"6 ^{1}H^{+} \rightarrow {}^{4}He^{++} + 2 ^{1}H^{+} + 2e^{+} + 2\nu + 2\gamma",
    r"6 {}^1 \! H^+ \rightarrow {}^4 \! He^{++} + 2 {}^1 \! H^+ + 2e^+ + 2\nu + 2\gamma",
    r"{}^2H + p \rightarrow {}^3He + \gamma",
    r"4 {}^1H \rightarrow {}^4He + 2e^+ + 2\nu",
    r"\displaystyle {}^{238}_{92} \rm{U} \rightarrow {}^{234}_{90} \rm{Th} + {}^4_2 \rm{He}^{2+}",
    r"\displaystyle {}^{234}_{90} \rm{Th} \rightarrow {}^{234}_{91} \rm{Pa} + \rm{e}^{-}",
    r"\displaystyle {}^{14} \rm{C} \rightarrow {}^{14} \rm{N} + \rm{e}^{-}",
    r"\displaystyle {}^3 \rm{H} \rightarrow {}^3 \rm{He} + \rm{e}^{-}",
]
CHEMISTRY = [
    r"\displaystyle 6 \mathrm{H}_2 \mathrm{O} + 6 \mathrm{CO}_2 \overset{\underset{\mathrm{sunlight}}{}}{\longrightarrow} "
    r"\mathrm{C}_6 \mathrm{H}_{12} \mathrm{O}_6 + 6 \mathrm{O}_2",
    r"\displaystyle \mathrm{O}_2 + \mathrm{h} \nu \rightarrow \mathrm{O} + \mathrm{O}",
    r"\displaystyle \mathrm{O} + \mathrm{O}_2 \rightarrow \mathrm{O}_3",
    r"\displaystyle \mathrm{CO}_2 + 2 \mathrm{H}_2 \mathrm{O} \rightarrow \mathrm{CH}_4 + 2 \mathrm{O}_2 "
    r"\rightarrow \mathrm{CO}_2 + \mathrm{O}_2 + 4 \mathrm{H\ (space)}",
]


class PicturesKeptInCanvas(unittest.TestCase):
    def test_found_by_alt_and_named_alike_in_export_and_live(self):
        for tag in (EXPORT_PIC, LIVE_PIC):
            a = B.img_attrs(tag)
            self.assertTrue(B.is_latex_picture(a))
            self.assertFalse(B.is_bitmap_equation(a))
            self.assertEqual(B.img_locator(a), "files/16956806")
        item = E.scan(f"<p>scales as: {EXPORT_PIC}</p>")[0]
        self.assertEqual((item["kind"], item["broken"]), ("picture", False))
        self.assertEqual(item["latex"], r"M_{Jeans} \propto \sqrt{\frac{T^3}{\rho}}")
        self.assertEqual(E.draft_entries([item]), [{"img": "files/16956806", "latex": item["latex"]}])

    def test_ordinary_alts_are_not_equations(self):
        for alt in ("Jupiter seen by Voyager 1", "$5 million budget", "", "Spacing between planets"):
            self.assertFalse(B.is_latex_picture({"src": "a.png", "alt": alt}), alt)

    def test_one_entry_converts_the_export_and_the_live_page(self):
        spec = {"equations": [{"img": "files/16956806", "latex": r"M_{Jeans} \propto \sqrt{\frac{T^3}{\rho}}"}]}
        for tag in (EXPORT_PIC, LIVE_PIC):
            report, notes = [], []
            c = B.apply_equations(f"<p>{tag}</p>", spec, "fullpage", B.Plain(), report, notes)
            self.assertEqual(report, [])
            self.assertIn('class="equation_image"', c)
            self.assertNotIn("Pictures/", c)

    def test_left_unconverted_it_fails_the_gate_with_the_fix(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x--FULL-PAGE.html")
            with open(path, "w") as f:
                f.write(f"<p>scales as: {LIVE_PIC}</p>")
            _, fails, _ = gate.check_page(path)
        self.assertTrue(any("picture of an equation files/16956806" in f and "equations` entry" in f for f in fails), fails)


class CutOffAlts(unittest.TestCase):
    def test_no_guess_and_the_picture_file_named(self):
        with tempfile.TemporaryDirectory() as d:
            mock = os.path.join(d, "Module-1", "mockups")
            pic = os.path.join(d, "export", "viewer", "files", "Pictures", "a748f001b796dfc35837e2429a5b5d7a05e6f880.png")
            os.makedirs(mock); os.makedirs(os.path.dirname(pic))
            open(pic, "wb").close()
            saved, B.EXPORT_REL = B.EXPORT_REL, "../../export/viewer/files/"
            try:
                items = E.scan("<p>" + "</p><p>".join(CUT_OFF) + "</p>", {"mock": mock})
            finally:
                B.EXPORT_REL = saved
        for it in items:
            self.assertEqual(it["kind"], "picture")
            self.assertTrue(it["damaged"])
            self.assertIsNone(it["latex"]); self.assertIsNone(it["suggestion"])
            self.assertIn("cut off", it["problem"])
        self.assertEqual(items[0]["file"], pic)
        entries = E.draft_entries(items)
        self.assertIn(f"read the equation from the picture ({pic})", entries[0]["_check"])
        self.assertIn("viewer/files/Pictures/8499085d", entries[1]["_check"])     # no copy on disk: the src

    def test_alt_damage(self):
        self.assertIsNone(B.alt_damage("$ x^2 $"))
        self.assertIsNone(B.alt_damage("$ a <ins>b</ins> c $"))
        self.assertIn("cut off", B.alt_damage("$  {<sup style="))
        self.assertIn("cut off", B.alt_damage("$ a <sup>b $"))

    def test_textile_damage_still_whole_is_repaired(self):
        # LaTeX "{}^{2}H + p \rightarrow {}^3He": Textile reads "^{2}H + p \rightarrow {}^" as superscript
        alt = r"$ {}<sup>{2}H + p \rightarrow {}</sup>3He $"
        self.assertEqual(B.suggest_latex(alt), r"{}^{2}H + p \rightarrow {}^3He")
        self.assertEqual(B.suggest_latex(r"$ x<sub>i</sub> + y $"), r"x~i~ + y")
        self.assertEqual(B.suggest_latex(r'$ M_{<span class="caps">ABC</span>} $'), r"M_{ABC}")
        self.assertEqual(B.suggest_latex("$ 2e<ins>x</ins> $"), "2e+x+")


class Symbols(unittest.TestCase):
    def test_real_symbol_pictures_draft_as_text(self):
        page = "".join(f"<p>a {teximage(alt, w, h, sha)} b</p>" for alt, sha, w, h, _ in SYMBOLS)
        page += f"<p>again {teximage(SYMBOLS[0][0], 15, 6, SYMBOLS[0][1])}</p>"
        items = E.scan(page)
        self.assertEqual([it["kind"] for it in items], ["symbol"] * 6)
        self.assertTrue(all(it["broken"] and not it["lint"] for it in items))
        entries = E.draft_entries(items)
        self.assertEqual(entries[0], {"img": "tex/f6d69be4", "text": "~", "expect": 2})
        self.assertEqual([e["text"] for e in entries], [s[4] for s in SYMBOLS])

    def test_text_entry_is_typed_and_shown_in_the_redline(self):
        page = f"<p>clouds ({teximage(SYMBOLS[0][0], 15, 6, SYMBOLS[0][1])}10 K)</p>"
        spec = {"equations": [{"img": "tex/f6d69be4", "text": "~"}]}
        report, notes = [], []
        c = B.apply_equations(page, spec, "fullpage", B.Plain(), report, notes)
        self.assertEqual((c, report), ("<p>clouds (~10 K)</p>", []))
        self.assertIn("equations: converted 0, typed 1 symbol(s) as text", notes)
        mk = Redline()
        red = B.apply_equations(page, spec, "mockup", mk, [], [])
        shown = mk.render(red)
        self.assertIn('<span class="rtag">OLD IMAGE</span> <code>$ \\sim $</code>', shown)
        self.assertIn('<span class="eq-new">~</span>', shown)

    def test_entities_for_symbols_outside_ascii(self):
        self.assertEqual(B.symbol_text(r"\times"), "&times;")
        self.assertEqual(B.symbol_text(r"\alpha"), "&alpha;")
        self.assertIsNone(B.symbol_text(r"P^2"))

    def test_bad_entries_refused(self):
        page = f"<p>{teximage(SYMBOLS[0][0], 15, 6, SYMBOLS[0][1])}</p>"
        for ent, why in (({"img": "tex/f6d69be4", "text": "<b>~</b>"}, "no tags"),
                         ({"img": "tex/f6d69be4", "text": "approximately equal to"}, "single symbol"),
                         ({"img": "tex/f6d69be4", "text": "~", "latex": r"\sim"}, "one of"),
                         ({"img": "tex/f6d69be4"}, "one of")):
            report = []
            B.apply_equations(page, {"equations": [ent]}, "fullpage", B.Plain(), report, [])
            self.assertTrue(report and why in report[0][0], (ent, report))


class Lint(unittest.TestCase):
    def test_the_real_mistakes_are_caught(self):
        au = B.lint_latex(r"1 {\rm AU} = 1.496 \times 10^{11} {\rm m}")
        self.assertEqual(len(au), 2)
        self.assertIn("the number 1 runs into the unit AU", au[0])
        self.assertIn("the number 10^{11} runs into the unit m", au[1])
        self.assertEqual(B.lint_latex(r"1\,{\rm AU} = 1.496 \times 10^{11}\,{\rm m}"), [])
        old = B.lint_latex(r"6 ^{1}H^{+} \rightarrow ^{4}He^{++} + 2 ^{1}H^{+} + 2e^{+} + 2\nu + 2\gamma")
        self.assertIn('a superscript hangs off "\\rightarrow"', old[0])
        self.assertIn("{}^{4}", old[0])
        fixed = B.lint_latex(REACTIONS[1])
        self.assertFalse(any("hangs off" in w for w in fixed))
        self.assertEqual(sum("sits on the number" in w for w in fixed), 2)      # 6 ^{1}H and 2 ^{1}H

    def test_correct_notation_stays_quiet(self):
        for latex in (r"M_{\rm Moon} &= 7.348 \times 10^{22} \, {\rm kg}", r"F_{\rm grav} \propto \frac{1}{R^2}",
                      r"P^2 \propto a^3", r"\displaystyle {}^A_Z X", REACTIONS[0], REACTIONS[2], REACTIONS[5],
                      REACTIONS[7], CHEMISTRY[0], r"v = \left (\frac{2\pi R}{P} \right)"):
            self.assertEqual(B.lint_latex(latex), [], latex)

    def test_a_temperature_is_not_a_mass_number(self):
        self.assertEqual(B.lint_latex(r"T \sim 10^{4} {\rm K}"), ["the number 10^{4} runs into the unit K: put \\, between them"])


class Reactions(unittest.TestCase):
    def test_every_real_reaction_balances(self):
        for latex in REACTIONS + CHEMISTRY:
            self.assertIsNone(B.check_reaction(latex), latex)

    def test_every_real_reaction_is_actually_understood(self):
        # an extra electron (nuclear) or oxygen atom (chemistry) must be caught, so None above meant "balances"
        for latex in REACTIONS:
            self.assertIn("charge", B.check_reaction(latex + r" + e^-") or "", latex)
        for latex in CHEMISTRY:
            self.assertIn("O ", B.check_reaction(latex + r" + \mathrm{O}") or "", latex)

    def test_mistakes_are_named_with_the_numbers(self):
        self.assertEqual(B.check_reaction(r"{}^{238}_{92}U \rightarrow {}^{243}_{90}Th + {}^4_2He"),
                         "the reaction does not balance: mass number 238 on the left, 247 on the right")
        self.assertEqual(B.check_reaction(r"{}^{14}C \rightarrow {}^{14}N + e^{+}"),
                         "the reaction does not balance: charge +6 on the left, +8 on the right")
        self.assertEqual(B.check_reaction(r"2 \mathrm{H}_2 + \mathrm{O}_2 \rightarrow \mathrm{H}_2\mathrm{O}"),
                         "the reaction does not balance: H 4 on the left, 2 on the right; O 2 on the left, 1 on the right")
        self.assertIsNone(B.check_reaction(r"A_2 \to B \to C"))                     # unknown symbols: no claim
        self.assertIn("step 2", B.check_reaction(r"\mathrm{CO}_2 \rightarrow \mathrm{C} + \mathrm{O}_2 \rightarrow \mathrm{C} + \mathrm{O}"))

    def test_non_reactions_and_unknown_notation_make_no_claim(self):
        for latex in (r"P^2 \propto a^3", r"\lim_{x \to 0} f(x)", r"x \to \infty", r"A \rightarrow B",
                      r"\displaystyle {}^A_Z X", r"(\mathrm{OH})_2 \rightarrow \mathrm{H}_2\mathrm{O}_2"):
            self.assertIsNone(B.check_reaction(latex), latex)

    def test_element_numbers(self):
        self.assertEqual((B.Z_OF["H"], B.Z_OF["U"], B.Z_OF["Th"], B.Z_OF["Pa"], B.Z_OF["Lr"]), (1, 92, 90, 91, 103))


class RecordedReview(unittest.TestCase):
    def fullpage(self, p):
        rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
        self.assertEqual(rc, 0, out)
        return p.path(p.full("jupiter"))

    def test_the_gate_requires_a_review(self):
        with Project() as p:
            path = self.fullpage(p)
            os.remove(E.review_path())
            _, fails, _ = gate.check_page(path)
            self.assertEqual(sum("equation not reviewed" in f for f in fails), 5)
            gate.ALLOW_UNREVIEWED_EQ = True
            try:
                _, fails, warns = gate.check_page(path)
            finally:
                gate.ALLOW_UNREVIEWED_EQ = False
            self.assertFalse(any("not reviewed" in f for f in fails))
            self.assertEqual(sum("equation not reviewed" in w for w in warns), 5)

    def test_approve_records_the_built_equations_once_verified(self):
        with Project() as p:
            self.fullpage(p)
            os.remove(E.review_path())
            self.assertEqual(quiet(E.approve, "1", "jupiter")[0], 2)               # who checked them?
            rc, out = quiet(E.approve, "1", "jupiter", "checkers A and B")
            self.assertEqual(rc, 0, out)
            rec = E.load_reviews()
            self.assertEqual(len(rec), 5)
            self.assertEqual({r["pages"][0] for r in rec.values()}, {"module-1/jupiter"})
            self.assertEqual({r["by"] for r in rec.values()}, {"checkers A and B"})
            os.remove(E.cache_path()); os.remove(E.review_path())
            rc, out = quiet(E.approve, "1", "jupiter", "someone")
            self.assertEqual(rc, 1)                                               # unverified: refused
            self.assertIn("verify these first", out)
            self.assertEqual(E.load_reviews(), {})

    def test_worksheet_lists_every_item(self):
        with Project() as p:
            self.fullpage(p)
            rc, out = quiet(E.review, "1", "jupiter")
            self.assertEqual(rc, 0, out)
            sheet = p.read("_work/module-1/equations-review.md")
            self.assertEqual(sheet.count("\n### "), 6)                            # 5 from pictures + 1 [[eq:]]
            self.assertIn("Symbol picture typed as text (`tex/f6d69be4`)", sheet)
            self.assertIn("- **Typed as:** `~`", sheet)
            self.assertIn("Equation already on the page or written in the spec", sheet)
            self.assertIn(f"https://{B.CANVAS_HOST}/equation_images/", sheet)
            self.assertIn("verified: ok; reviewed: yes", sheet)
            self.assertIn("- **Its alt text, as stored:** `$ M_{Jeans}", sheet)

    def test_gate_lists_the_automatic_checks_as_warnings(self):
        with Project() as p:
            spec = p.load(p.spec("jupiter"))
            spec["equations"][1]["latex"] = r"c = 3 \times 10^8 {\rm m}"
            p.dump(p.spec("jupiter"), spec)
            path = self.fullpage(p)
            _, fails, warns = gate.check_page(path)
            self.assertTrue(any("equation check: the number 10^8 runs into the unit m" in w for w in warns), warns)


if __name__ == "__main__":
    unittest.main()
