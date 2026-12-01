"""The hero lands where intended, keeps ids, says what it removed, and never ships unreviewed."""
import os, re, unittest
from util import B, Project, quiet
import build_page

BODY = ("<p>In this section we will:</p>\n<ul><li>learn</li></ul>\n<p>Body text.</p>\n"
        "<h2>Summary</h2>\n<p>Done.</p>")
SPEC = {"outdated": [], "additions": [], "objectives": ["Explain x."],
        "self_checks": [{"q": "Q?", "a": "A."}] * 3}
HERO = {"section": "S", "title": "Jupiter", "hook": "Hook.", "url": "https://u/h.jpg", "credit": "C."}


def build(top, **hero_extra):
    notes = []
    c, report = B.apply_page(top + "\n" + BODY, SPEC, {"hero": dict(HERO, **hero_extra)}, "fullpage", "1",
                             notes=notes)
    return c, report, notes


def hero_h2(c):
    return re.search(r'<h2[^>]*color: #ffffff[^>]*>', c).group(0)


class WhereTheHeroGoes(unittest.TestCase):
    def test_modes(self):
        cases = [
            ('<h2 id="1">Jupiter</h2>\n<figure class="lead"><img src="a.jpg" alt="a" /></figure>', "title+figure"),
            ('<h2 id="1">Jupiter</h2>\n<figure><img src="a.jpg" alt="a" /></figure>', "title+figure"),
            ('<h2 id="index">Jupiter</h2>', "title"),
            ('<h2>Jupiter</h2>', "title"),                    # reads as the hero title
            ('<h2>Introduction</h2>', "prepend"),             # a real section heading is kept
            ('<p>Opening paragraph.</p>', "prepend"),
        ]
        for top, mode in cases:
            with self.subTest(top=top):
                self.assertEqual(B.find_hero(top + BODY, "Jupiter").mode, mode)

    def test_figure_with_attributes_is_replaced(self):
        c, report, notes = build('<h2 id="1">Jupiter</h2>\n<figure class="lead"><img src="a.jpg" alt="a" />'
                                 '<figcaption><sup>Voyager view</sup></figcaption></figure>')
        self.assertEqual(report, [])
        self.assertNotIn("a.jpg", c)
        self.assertEqual(c.count(">Jupiter</h2>"), 1)
        self.assertTrue(any('"Voyager view"' in n and "keep_top_figure" in n for n in notes))

    def test_keep_top_figure(self):
        c, _, notes = build('<h2 id="1">Jupiter</h2>\n<figure><img src="a.jpg" alt="a" /></figure>',
                            keep_top_figure=True)
        self.assertIn("a.jpg", c)
        self.assertLess(c.index("Hook."), c.index("a.jpg"))
        self.assertTrue(any("kept the first figure" in n for n in notes))

    def test_title_only_is_replaced_not_duplicated(self):
        c, _, _ = build('<h2 id="index">Jupiter</h2>')
        self.assertEqual(c.count(">Jupiter</h2>"), 1)
        self.assertIn('id="index"', hero_h2(c))          # id carried over (in-page links keep working)

    def test_introduction_heading_is_kept(self):
        c, _, notes = build('<h2>Introduction</h2>')
        self.assertIn("<h2>Introduction</h2>", c)
        self.assertTrue(any("added above the page" in n for n in notes))

    def test_prepended_hero_does_not_steal_an_existing_id(self):
        c, _, _ = build('<h2 id="1">Introduction</h2>\n<p>x</p>')
        self.assertEqual(B.find_hero('<h2 id="1">Introduction</h2>\n<p>x</p>', "Jupiter").mode, "title")
        c, _, _ = build('<p>Opening.</p>\n<h3 id="1">Part one</h3>')
        self.assertNotIn("id=", hero_h2(c))
        self.assertIn('<h3 id="1">', c)
        self.assertNotIn('id="1-2"', c)


class LiveVersusExport(unittest.TestCase):
    def _set_tops(self, p, live_top, export_top):
        for rel, top in ((p.live("jupiter"), live_top), (p.export("jupiter"), export_top)):
            h = p.read(rel)
            h = re.sub(r'\A<h2 id="1">Jupiter</h2>\n<figure>.*?</figure>', lambda m: top, h, count=1, flags=re.S)
            p.write(rel, h)

    def test_live_figure_with_attributes_matches_export(self):
        with Project() as p:
            h = p.read(p.live("jupiter")).replace("<figure><img src=\"https://swinburne.instructure.com/courses/12345/files/1001",
                                                  "<figure class=\"x\"><img src=\"https://swinburne.instructure.com/courses/12345/files/1001", 1)
            p.write(p.live("jupiter"), h)
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 0, out)
            self.assertNotIn("files/1001", p.read(p.full("jupiter")))

    def test_mismatch_stops_the_full_page(self):
        with Project() as p:
            self._set_tops(p, live_top='<h2 class="x">Old name</h2>',
                           export_top='<h2 id="1">Jupiter</h2>\n<figure><img src="a.jpg" alt="a" /></figure>')
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn('"prepend"', out)
            self.assertIn('"title+figure"', out)
            self.assertFalse(os.path.exists(p.path(p.full("jupiter"))))
            cfg = p.load(p.cfg("jupiter")); cfg["hero_mode"] = "prepend"; p.dump(p.cfg("jupiter"), cfg)
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 0, out)

    def test_empty_live_file_says_paste_first(self):
        with Project() as p:
            p.write(p.live("jupiter"), "\n")
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn("paste the page's live Canvas HTML", out)


if __name__ == "__main__":
    unittest.main()
