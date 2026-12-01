"""`outdated` edits keep links and markup intact, or refuse with a way forward."""
import unittest
from util import B

LINK = '<a class="lexicon-term" href="https://x/cosmos/M/moon">moons</a>'


def run(raw, quote, fix, **kw):
    """Apply one outdated edit the way apply_page does; return (html or None, problem, notes)."""
    s, e, new, cnt, problem, notes = B.plan_replace(raw, quote, fix, **kw)
    if cnt != 1 or problem:
        return None, problem or f"count={cnt}", notes
    return raw[:s] + new + raw[e:], None, notes


class Links(unittest.TestCase):
    def test_link_is_put_back_when_its_text_appears_once(self):
        out, problem, notes = run(f"<p>Jupiter has 79 known {LINK} in total.</p>",
                                  "Jupiter has 79 known moons", "Jupiter has 95 confirmed moons")
        self.assertIsNone(problem)
        self.assertEqual(out, f"<p>Jupiter has 95 confirmed {LINK} in total.</p>")
        self.assertTrue(any("kept the link" in n for n in notes))

    def test_ambiguous_link_text_is_refused_with_the_html(self):
        _, problem, _ = run(f"<p>Jupiter has 79 known {LINK}.</p>", "Jupiter has 79 known moons",
                            "95 moons, more moons than before")
        self.assertIn("2 times", problem)
        self.assertIn(LINK, problem)

    def test_missing_link_text_is_refused(self):
        _, problem, _ = run(f"<p>Jupiter has 79 known {LINK}.</p>", "Jupiter has 79 known moons",
                            "Jupiter has 95 known satellites")
        self.assertIn("0 times", problem)

    def test_repeated_word_keeps_the_same_occurrence(self):
        raw = ('<p>Of the 88 constellations, many are <a class="lexicon-term" href="https://x/C">constellations'
               '</a> first labeled in Mesopotamia.</p>')
        out, problem, _ = run(raw, "Of the 88 constellations, many are constellations first labeled",
                              "Of the 88 constellations, most are constellations first named")
        self.assertIsNone(problem)
        self.assertIn('most are <a class="lexicon-term" href="https://x/C">constellations</a> first named', out)
        self.assertEqual(out.count("<a "), 1)

    def test_word_count_change_with_repeats_is_refused(self):
        raw = '<p>Of 88 constellations, many are <a href="https://x/C">constellations</a> today.</p>'
        _, problem, _ = run(raw, "Of 88 constellations, many are constellations today",
                            "Of 88 constellations, many constellations are constellations today")
        self.assertIn("3 times (the quote 2)", problem)
        _, problem, _ = run(raw, "Of 88 constellations, many are constellations today", "Many constellations today")
        self.assertIn("1 times (the quote 2)", problem)   # which mention survived is unknown: refuse

    def test_link_on_a_glued_mention_is_not_moved_to_another(self):
        # a real course's case: the linked mention runs into the next word ("energyand"), a later one does not
        raw = ('<p>converted into <a href="https://x/KE">kinetic energy</a>and heat, converting kinetic energy '
               'of the body.</p>')
        _, problem, _ = run(raw, "converted into kinetic energyand heat, converting kinetic energy of the body",
                            "converted into kinetic energyand heat, converting kinetic energy of the body")
        self.assertIn("(the quote 2)", problem)

    def test_dropped_line_break_is_noted(self):
        raw = "<p>176 Earth days, and<br>1 Mercury sidereal day is 58 Earth days.</p>"
        _, problem, notes = run(raw, "176 Earth days, and1 Mercury sidereal day", "176 Earth days, and one sidereal day")
        self.assertIsNone(problem)
        self.assertTrue(any("line break" in n for n in notes), notes)

    def test_link_text_never_matched_inside_another_links_href(self):
        raw = ('<p>The <a href="https://x/cosmos/M/Moon">lunar</a> surface of the '
               '<a href="https://x/cosmos/M/Moon">Moon</a> is grey.</p>')
        _, problem, _ = run(raw, "The lunar surface of the Moon is grey", "The lunar surface is grey")
        self.assertIn("0 times", problem)                 # "Moon" only survives inside the href: refuse
        out, problem, _ = run(raw, "The lunar surface of the Moon is grey", "The lunar surface of our Moon is grey")
        self.assertIsNone(problem)
        self.assertEqual(out, '<p>The <a href="https://x/cosmos/M/Moon">lunar</a> surface of our '
                              '<a href="https://x/cosmos/M/Moon">Moon</a> is grey.</p>')

    def test_curly_and_straight_apostrophes_match(self):
        raw = '<p>Use <a href="https://w">John Walker’s viewer</a> to see the Moon today.</p>'
        out, problem, _ = run(raw, "Use John Walker's viewer to see the Moon today", "Use John Walker's viewer to see the Moon")
        self.assertIsNone(problem)
        self.assertIn('<a href="https://w">John Walker\'s viewer</a>', out)

    def test_empty_links_are_kept_and_image_links_refused(self):
        raw = '<p>Ejecta flew 800 km.<a class="btn" href="#index"></a> More text here.</p>'
        out, problem, notes = run(raw, "Ejecta flew 800 km. More text", "Ejecta flew 900 km. More text")
        self.assertIsNone(problem)
        self.assertIn('<a class="btn" href="#index"></a>Ejecta flew 900 km.', out)
        raw = '<p>See the map <a href="https://m"><img src="m.png" alt="map" /></a> of Mars here.</p>'
        _, problem, _ = run(raw, "See the map of Mars here", "See the new map of Mars here")
        self.assertIn("image link", problem)

    def test_drop_links_drops_on_purpose(self):
        out, problem, _ = run(f"<p>Jupiter has 79 known {LINK}.</p>", "Jupiter has 79 known moons",
                              "Jupiter has 95 known satellites", drop_links=True)
        self.assertIsNone(problem)
        self.assertEqual(out, "<p>Jupiter has 95 known satellites.</p>")

    def test_author_written_link_html_is_trusted(self):
        fix = 'Jupiter has 95 <a href="https://y">moons</a>'
        out, problem, _ = run(f"<p>Jupiter has 79 known {LINK}.</p>", "Jupiter has 79 known moons", fix)
        self.assertIsNone(problem)
        self.assertIn(fix, out)

    def test_footnote_marker_is_refused(self):
        raw = '<p>It has 79 moons.<sup id="fnref1"><a href="#fn1">1</a></sup> More text.</p>'
        _, problem, _ = run(raw, "It has 79 moons.1 More", "It has 95 moons. More")
        self.assertIn("footnote", problem)


class Matching(unittest.TestCase):
    def test_spaces_around_a_textless_tag_collapse(self):
        raw = '<p>In this activity, we will investigate <span class="x"></span> the evolution of Mars.</p>'
        self.assertEqual(B.find_span(raw, "we will investigate the evolution")[2], 1)

    def test_tags_without_spaces_still_join_words(self):
        self.assertEqual(B._norm_index("<p>gravity<br />and</p>")[0], "gravityand")


class Formatting(unittest.TestCase):
    def test_formatting_cut_at_the_left_edge_is_pulled_in(self):
        out, problem, notes = run("<p>The <em>Juno</em> probe will arrive in 2016.</p>",
                                  "Juno probe will arrive in 2016", "Juno probe arrived in 2016")
        self.assertIsNone(problem)
        self.assertEqual(out, "<p>The Juno probe arrived in 2016.</p>")
        self.assertTrue(any("<em>" in n for n in notes))

    def test_formatting_cut_at_the_right_edge_is_pulled_in(self):
        out, problem, _ = run("<p>It will reach <em>Jupiter</em> soon.</p>",
                              "will reach Jupiter", "reached <em>Jupiter</em>")
        self.assertIsNone(problem)
        self.assertEqual(out, "<p>It reached <em>Jupiter</em> soon.</p>")

    def test_superscripts_must_survive(self):
        raw = "<p>The tail is typically 10<sup>7</sup> km long.</p>"
        _, problem, _ = run(raw, "The tail is typically 107 km long", "The tail is often 107 km long")
        self.assertIn("<sup>7</sup>", problem)
        out, problem, _ = run(raw, "The tail is typically 107 km long", "The tail is often 10<sup>7</sup> km long")
        self.assertIsNone(problem)
        self.assertIn("10<sup>7</sup>", out)
        out, problem, _ = run(raw, "The tail is typically 107 km long", "The tail is often ten million km long",
                              drop_formatting=True)
        self.assertIsNone(problem)

    def test_bold_dropped_is_named(self):
        raw = "<p>Astronomers use star groupings called <strong>constellations</strong> to map the sky.</p>"
        out, problem, notes = run(raw, "groupings called constellations to map", "groupings called constellations to chart")
        self.assertIsNone(problem)
        self.assertTrue(any('<strong> on "constellations"' in n for n in notes), notes)

    def test_footnote_with_drop_links_is_not_blocked_by_the_superscript_rule(self):
        raw = '<p>It has 79 moons.<sup id="fnref1"><a href="#fn1">1</a></sup> More text.</p>'
        _, problem, _ = run(raw, "It has 79 moons.1 More", "It has 95 moons. More", drop_links=True)
        self.assertIsNone(problem)

    def test_formatting_cut_mid_way_is_refused(self):
        _, problem, _ = run("<p>The probe <em>Juno arrived in 2016</em> and is still orbiting.</p>",
                            "arrived in 2016 and is still orbiting", "arrived in 2016 and has finished")
        self.assertIn("formatting", problem)

    def test_crossing_a_paragraph_is_refused(self):
        _, problem, _ = run("<p>First ends here.</p>\n<p>Second starts here.</p>",
                            "ends here. Second starts", "x")
        self.assertIn("paragraph", problem)

    def test_plain_quote_unchanged_behaviour(self):
        out, problem, notes = run("<p>The Juno spacecraft will arrive in 2016.</p>",
                                  "will arrive in 2016", "arrived in 2016")
        self.assertEqual((out, problem, notes), ("<p>The Juno spacecraft arrived in 2016.</p>", None, []))


class ThroughTheBuild(unittest.TestCase):
    def test_refusal_is_reported_and_nothing_written(self):
        import os, build_page
        from util import Project, quiet
        with Project() as p:
            spec = p.load(p.spec("jupiter"))
            spec["outdated"][0]["fix"] = "Jupiter has 95 known satellites"
            p.dump(p.spec("jupiter"), spec)
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn("REFUSED", out)
            self.assertIn('href="https://astronomy.swin.edu.au/cosmos/M/Moon"', out)
            self.assertFalse(os.path.exists(p.path(p.full("jupiter"))))



class Images(unittest.TestCase):
    """A quote that spans an image (an equation, say) must not silently delete it."""
    RAW = ('<p>Kepler found <img class="teximage" src="http://astronomy.swin.edu.au/cms/sao/files/tex/'
           'e51a1b9a62571ddc17194d53999b7694214ff560.png" alt="$ P^2 \\propto r^3 $" width="70" height="18"> '
           'for every planet.</p>')

    def test_quote_spanning_an_image_is_refused(self):
        _, problem, _ = run(self.RAW, "Kepler found for every planet", "Kepler found it for all planets")
        self.assertIn("an image", problem)
        self.assertIn("[[eq:", problem)

    def test_allowed_when_the_fix_keeps_an_equation(self):
        fix = "Kepler found " + B.eq_tag("P^2 \\propto a^3", "fullpage") + " for all planets"
        out, problem, _ = run(self.RAW, "Kepler found for every planet", fix)
        self.assertIsNone(problem)
        self.assertIn('class="equation_image"', out)

    def test_drop_images_drops_on_purpose(self):
        out, problem, _ = run(self.RAW, "Kepler found for every planet", "Kepler found a pattern",
                              drop_images=True)
        self.assertIsNone(problem)
        self.assertNotIn("<img", out)

    def test_drop_links_alone_no_longer_drops_an_image_link(self):
        raw = '<p>See the map <a href="https://m"><img src="m.png" alt="map" /></a> of Mars here.</p>'
        _, problem, _ = run(raw, "See the map of Mars here", "See the new map of Mars here", drop_links=True)
        self.assertIn("image link", problem)

    def test_a_linked_image_names_both_flags_whichever_is_set_first(self):
        raw = '<p>See the map <a href="https://m"><img src="m.png" alt="map" /></a> of Mars here.</p>'
        args = (raw, "See the map of Mars here", "See the new map of Mars here")
        for flags in ({}, {"drop_links": True}):
            _, problem, _ = run(*args, **flags)
            self.assertIn("set drop_images: true and drop_links: true", problem)
        _, problem, _ = run(*args, drop_images=True)
        self.assertIn("set drop_links: true as well as drop_images: true", problem)
        out, problem, _ = run(*args, drop_images=True, drop_links=True)
        self.assertIsNone(problem)
        self.assertEqual(out, "<p>See the new map of Mars here.</p>")
        _, problem, _ = run(self.RAW, "Kepler found for every planet", "Kepler found a pattern")
        self.assertNotIn("drop_links", problem)                                 # an image not in a link


if __name__ == "__main__":
    unittest.main()
