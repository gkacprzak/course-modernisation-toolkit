"""The redline shares the build's pipeline, shows every edit type, and refuses to drift."""
import re, unittest
from util import B, Project, quiet
import build_redline as R

KEYS = ("jupiter", "europa-ocean")


class RedlineShowsEverything(unittest.TestCase):
    def test_both_fixture_pages_build(self):
        with Project() as p:
            for k in KEYS:
                rc, out = quiet(R.build_redline, "1", k)
                self.assertEqual(rc, 0, out)

    def test_every_edit_type_is_visible(self):
        with Project() as p:
            quiet(R.build_redline, "1", "jupiter")
            h = p.read(p.redline("jupiter"))
            self.assertIn('<ins>95</ins>', h)                                   # outdated: word diff
            self.assertIn('<ins> masses</ins>', h)                              # raw edit
            self.assertIn('<li class="removed-li">A fabricated reference', h)   # remove_li
            self.assertIn('bands.jpg', h.split('class="removed-block"', 3)[2])  # replace_img: old shown
            self.assertIn('Callisto in 1979.', h)                               # replace_after_heading
            self.assertIn('<ins class="auto">colours</ins>', h)                 # spelling (finalise)
            self.assertIn('retired-site.example.com', h)                        # unwrapped link listed
            self.assertIn('References (4)', h)                                  # same refs as attach_refs
            self.assertIn('Sheppard, S. S. &amp; Jewitt', h)                    # "&" escaped like attach_refs

    def test_selfcheck_before_is_honoured(self):
        with Project() as p:
            quiet(R.build_redline, "1", "europa-ocean")
            h = p.read(p.redline("europa-ocean"))
            self.assertLess(h.index("Check your understanding"), h.index("<h3>Overview</h3>"))

    def test_unplaced_edit_fails_and_writes_nothing(self):
        with Project() as p:
            spec = p.load(p.spec("jupiter"))
            spec["additions"].append({"anchor": "no such sentence anywhere", "what": "x"})
            p.dump(p.spec("jupiter"), spec)
            rc, out = quiet(R.build_redline, "1", "jupiter")
            self.assertEqual(rc, 1)
            self.assertIn("no such sentence", out)
            self.assertFalse(__import__("os").path.exists(p.path(p.redline("jupiter"))))


class DriftIsCaught(unittest.TestCase):
    def test_a_writer_that_misplaces_an_edit_is_refused(self):
        class Drifting(R.Redline):
            def insert(self, c, pos, new, kind):          # writes one extra character
                return super().insert(c, pos, new + "!", kind)
        saved = R.Redline
        R.Redline = Drifting
        try:
            with Project():
                rc, out = quiet(R.build_redline, "1", "jupiter")
        finally:
            R.Redline = saved
        self.assertEqual(rc, 1)
        self.assertIn("redline drift", out)


class PlaceholdersAreInvisibleToLookups(unittest.TestCase):
    S1, E1 = "<!--rl:1:ins-->", "<!--rl:1:end-->"

    def test_objectives_box_still_found(self):
        c = f"<p>In this section we {self.S1}will{self.E1}:</p>{self.S1}\n<ul><li>a</li></ul><p>x</p>"
        self.assertIsNotNone(B.find_objectives_pos(c))

    def test_heading_text_still_matches(self):
        c = f"<h3>The {self.S1}moons{self.E1}</h3><p>x</p>"
        self.assertIsNotNone(B.find_heading_end(c, "The moons"))

    def test_raw_find_spans_a_placeholder(self):
        c = f"<p>318 M<sub>Earth{self.S1}</sub> and</p>"
        hits = R.Redline().find_exact(c, "M<sub>Earth</sub>")
        self.assertEqual(len(hits), 1)
        s, e = hits[0]
        self.assertEqual(R.SENT.sub("", c[s:e]), "M<sub>Earth</sub>")


class DiffHelpers(unittest.TestCase):
    def test_moved_tags_are_not_shown_as_changes(self):
        self.assertEqual(R.word_diff('<a href="x">moons</a>,', "moons,"), "moons,")

    def test_auto_diff_never_marks_inside_attributes(self):
        before = '<img alt="Io – volcanic" src="a.jpg" /><p>Io – volcanic</p>'
        after = '<img alt="Io, volcanic" src="a.jpg" /><p>Io, volcanic</p>'
        out = R.auto_diff(before, after)
        tag = re.match(r"<img[^>]*>", out).group(0)
        self.assertNotIn("<ins", tag)
        self.assertIn('<ins class="auto">Io,</ins>', out)

    def test_auto_diff_skips_recorded_edits(self):
        before = f"<p>{PlaceholdersAreInvisibleToLookups.S1}color{PlaceholdersAreInvisibleToLookups.E1} color</p>"
        after = before.replace("color", "colour")
        out = R.auto_diff(before, after)
        self.assertEqual(out.count('<ins class="auto">'), 1)



class RedlineEquations(unittest.TestCase):
    def test_conversions_shown_inline_and_drift_check_holds(self):
        with Project() as p:
            rc, out = quiet(R.build_redline, "1", "jupiter")
            self.assertEqual(rc, 0, out)
            self.assertIn("equations=4 symbols=1", out)
            h = p.read(p.redline("jupiter"))
            self.assertEqual(h.count('class="eq-new"'), 5)
            self.assertIn("&lt;ins&gt;", h)                                       # the mangled old alt, escaped
            self.assertIsNone(re.search(r'<p>(?:(?!</p>).)*<div class="(?:added|removed)-block">', h, re.S))
            self.assertIn("5 images converted (4 to equations, 1 symbol(s) typed as text)", h)
            self.assertIn('<span class="eq-new">~</span>', h)

    def test_equation_added_inside_a_fix_is_highlighted(self):
        out = R.word_diff("the law states", "the law " + B.eq_tag("P^2 \\propto a^3", "mockup") + " states")
        self.assertRegex(out, r'<ins><img class="equation_image"[^>]*/></ins>')

    def test_swapping_an_image_is_a_change(self):
        out = R.word_diff('<img src="a.png" alt="a" />', '<img src="b.png" alt="b" />')
        self.assertIn("<del>[image]</del>", out)
        self.assertIn('<ins><img src="b.png"', out)


if __name__ == "__main__":
    unittest.main()
