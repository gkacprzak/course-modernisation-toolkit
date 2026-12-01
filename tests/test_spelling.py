"""British spelling: broad coverage, but never in names, URLs, code or cited titles."""
import unittest
from util import B


def uk(s):
    skipped = []
    return B.normalise_spelling(s, skipped=skipped), skipped


class Spelling(unittest.TestCase):
    def test_common_words(self):
        out, _ = uk("<p>We analyzed the color of the center; the fiber was gray. It traveled 3 kilometers "
                    "toward the vapor. Organize, ionization, modeling, catalog, artifact.</p>")
        self.assertEqual(out, "<p>We analysed the colour of the centre; the fibre was grey. It travelled 3 "
                              "kilometres towards the vapour. Organise, ionisation, modelling, catalogue, artefact.</p>")

    def test_sentence_start_capitals(self):
        self.assertEqual(uk("<p>Color matters. Analyzing it helps.</p>")[0], "<p>Colour matters. Analysing it helps.</p>")

    def test_proper_names_are_left_alone_and_reported(self):
        out, skipped = uk("<p>Goddard Space Flight Center; World Health Organization; Department of Defense; "
                          "Scientific Visualization Studio.</p>")
        for name in ("Center", "Organization", "Defense", "Visualization"):
            self.assertIn(name, out)
            self.assertIn(name, skipped)

    def test_deliberate_exclusions(self):
        src = "<p>a light meter, a micrometer, the program, a disk, 5 percent, the Paleozoic</p>"
        self.assertEqual(uk(src)[0], src)

    def test_gray_the_si_unit(self):
        self.assertEqual(uk("<p>a dose of 5 gray in a gray cloud</p>")[0], "<p>a dose of 5 gray in a grey cloud</p>")

    def test_urls_and_attributes_untouched(self):
        src = '<p><a href="http://www.color.org/a" title="color">www.color.org/a</a> and https://x.org/colored</p>'
        self.assertEqual(uk(src)[0], src)

    def test_references_and_code_untouched(self):
        src = ("<p>color</p><h3>References</h3><ol><li>Smith 2001, The color of Mars</li></ol>"
               "<h2>Next</h2><p>colors <code>color</code></p>")
        self.assertEqual(uk(src)[0], "<p>colour</p><h3>References</h3><ol><li>Smith 2001, The color of Mars</li></ol>"
                                     "<h2>Next</h2><p>colours <code>color</code></p>")

    def test_no_partial_words(self):
        src = "<p>diameter, parameter, colorimetry-free, decolorize</p>"
        self.assertEqual(uk(src)[0], src)

    def test_explicit_pairs_still_work(self):
        self.assertEqual(B.normalise_spelling("<p>color colors</p>", pairs=[("color", "colour")]),
                         "<p>colour colors</p>")



class EquationsSurviveSpelling(unittest.TestCase):
    def test_real_equation_tags_are_byte_identical(self):
        from test_equations import REAL_ALTS
        for alt, _, _ in REAL_ALTS:
            latex = B.clean_latex(alt)[0] or B.suggest_latex(alt)
            tag = "<p>" + B.eq_tag(latex, "fullpage") + "</p>"
            self.assertEqual(B.normalise_spelling(tag), tag, latex)
        tag = "<p>" + B.eq_tag(r"\\text{color} \\, center", "fullpage") + "</p>"
        self.assertEqual(B.normalise_spelling(tag), tag)


if __name__ == "__main__":
    unittest.main()
