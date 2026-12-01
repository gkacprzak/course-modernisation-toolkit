"""strip_dashes: no em/en dash survives, and none is turned into the wrong punctuation."""
import unittest
from util import B, Project, quiet
import gate

CASES = [
    # compounds keep a hyphen (the original turned these into commas)
    ("Hertzsprung–Russell", "Hertzsprung-Russell"),
    ("Shoemaker–Levy 9", "Shoemaker-Levy 9"),
    ("Earth&ndash;Moon system", "Earth-Moon system"),
    ("criss–crossed", "criss-crossed"),
    ("Type–II", "Type-II"),
    # ranges read " to "
    ("5–10 km", "5 to 10 km"),
    ("from 1990 – 2020", "from 1990 to 2020"),
    ("1,000–2,000 km", "1,000 to 2,000 km"),
    ("0.8 AU–1.1 AU", "0.8 AU to 1.1 AU"),
    ("10<sup>3</sup>–10<sup>4</sup> K", "10<sup>3</sup> to 10<sup>4</sup> K"),
    ("20–30 &deg;C", "20 to 30 &deg;C"),
    ("1.5–2 per cent", "1.5 to 2 per cent"),
    # a dash before a number is a minus sign
    ("around –145 °C", "around &minus;145 °C"),
    ("(–40 °C)", "(&minus;40 °C)"),
    # short superscripts: exponents and charges get a minus; footnote ranges a hyphen
    ("M<sup>2–</sup>", "M<sup>2&minus;</sup>"),
    ("s<sup>&ndash;1</sup>", "s<sup>&minus;1</sup>"),
    ("<sup>1–3</sup>", "<sup>1-3</sup>"),
    ("10<sup>−1</sup>", "10<sup>−1</sup>"),
    # captions/credits are long superscripts: normal text rules, never a minus sign
    ("<sup>Io – Jupiter's moon, 1979–1996</sup>", "<sup>Io, Jupiter's moon, 1979 to 1996</sup>"),
    # parenthetical dashes become commas
    ("Jupiter — the giant — is big", "Jupiter, the giant, is big"),
    ("Jupiter—the giant—is big", "Jupiter, the giant, is big"),
    ("Apollo 11 landed – 1969", "Apollo 11 landed, 1969"),
    # a dash opening a line or block is dropped
    ("<br />– bullet text", "<br />bullet text"),
    ("<p>— item</p>", "<p>item</p>"),
    ("<li>– item</li>", "<li>item</li>"),
    # numeric entities are dashes too
    ("a&#8212;b", "a, b"),
    ("a&#x2013;b", "a-b"),
    # URLs keep their dash (percent-encoded: same address), alt text follows the text rules
    ('<img src="https://u.org/Shoemaker–Levy_9.jpg" alt="Io – volcanic" />',
     '<img src="https://u.org/Shoemaker%E2%80%93Levy_9.jpg" alt="Io, volcanic" />'),
    ("background-image: url('https://u.org/a–b.jpg')", "background-image: url('https://u.org/a%E2%80%93b.jpg')"),
    ('<a href="https://u.org/x–y">x</a>', '<a href="https://u.org/x%E2%80%93y">x</a>'),
    # footnote markers are left alone
    ('<sup class="footnote">[<a href="u">2</a>]</sup>', '<sup class="footnote">[<a href="u">2</a>]</sup>'),
]


class StripDashes(unittest.TestCase):
    def test_cases(self):
        for src, want in CASES:
            with self.subTest(src=src):
                self.assertEqual(B.strip_dashes(src), want)

    def test_idempotent_and_dash_free(self):
        for src, _ in CASES:
            out = B.strip_dashes(src)
            self.assertEqual(B.strip_dashes(out), out)
            self.assertEqual(B.count_dashes(out), 0, out)

    def test_count_dashes_sees_every_spelling(self):
        self.assertEqual(B.count_dashes("a – b &ndash; c &#8212; d &#x2014; e ‒ f &mdash; g"), 6)
        self.assertEqual(B.count_dashes("a - b &minus; c −1"), 0)

    def test_anchor_typed_with_hyphen_matches_minus(self):
        self.assertEqual(B.find_span("<p>around &minus;145 °C</p>", "around -145 °C")[2], 1)


class GateCountsEntityDashes(unittest.TestCase):
    def test_entity_dashes_fail_the_gate(self):
        with Project() as p:
            p.write("x--FULL-PAGE.html", "<p>A &#8212; B and C &ndash; D</p>")
            _, fails, _ = gate.check_page(p.path("x--FULL-PAGE.html"))
            self.assertIn("1 em dash(es)", fails)
            self.assertIn("1 en dash(es)", fails)


class BuiltPagesHaveNoDashes(unittest.TestCase):
    def test_fixture_pages(self):
        import build_page
        with Project() as p:
            for k in ("jupiter", "europa-ocean"):
                for mode in ("mockup", "fullpage"):
                    rc, out = quiet(build_page.build, "1", k, mode)
                    self.assertEqual(rc, 0, out)
                h = p.read(p.full("jupiter"))
            self.assertIn("Shoemaker%E2%80%93Levy_9_impact.jpg", h)
            self.assertIn("around &minus;145 °C", h)
            self.assertIn("Hertzsprung-Russell", h)
            self.assertNotIn("&minus; imaged", h)



class EquationsSurviveDashRemoval(unittest.TestCase):
    def test_real_equation_tags_are_byte_identical(self):
        from test_equations import REAL_ALTS
        for alt, _, _ in REAL_ALTS:
            latex = B.clean_latex(alt)[0] or B.suggest_latex(alt)
            tag = "<p>" + B.eq_tag(latex, "fullpage") + "</p>"
            self.assertEqual(B.strip_dashes(tag), tag, latex)


if __name__ == "__main__":
    unittest.main()
