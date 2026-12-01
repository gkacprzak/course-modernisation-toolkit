"""Canvas equation images: building, cleaning, detecting, converting, verifying and sweeping."""
import json, os, unittest
from util import B, Project, quiet
import build_page, equations as E

# The 20 bitmap equations of a real course (alt text, width, height), all `teximage`
# pictures on the retired SAO CMS. One alt was mangled by the CMS's text filter ("+...+" -> <ins>).
REAL_ALTS = [
    ('$ 1 {\\rm AU} = 1.496 \\times 10^{11} {\\rm m}  $', 197, 19),
    ('$ 1 {\\rm AU} = 1.496 \\times 10^{11} {\\rm m}  $', 197, 19),
    ('$  v_e \\propto \\sqrt{M} $', 87, 22),
    ('$ v_e \\propto \\sqrt{1/d} $', 100, 26),
    ('$\\displaystyle  v_e = \\sqrt{\\frac {2GM} {r_p}} $', 121, 65),
    ('$  P^2 \\propto r^3  $', 70, 18),
    ('$ P^2 \\propto r^3 $', 70, 18),
    ('$\\displaystyle  P^2 = \\left (\\frac{4\\pi^2}{GM} \\right) R^3  $', 155, 52),
    ('$\\displaystyle  F_{\\rm grav} = \\left (\\frac{GMm}{R^2} \\right) \\qquad \\qquad F_{\\rm cent} = \\left (\\frac{mv^2}{R} \\right)  $', 392, 52),
    ('$\\displaystyle  v = \\left (\\frac{{\\rm distance}}{{\\rm time}} \\right) = \\left (\\frac{2\\pi R}{P} \\right)  $', 249, 52),
    ('$ P^2 \\propto a^3 $', 71, 18),
    ('$  P^2 \\propto a^3  $', 71, 18),
    ('$\\displaystyle  F_{\\rm grav} \\propto \\left (\\frac{1}{R^2} \\right)  $', 128, 52),
    ('$ F_{\\rm grav} \\propto \\frac{1}{R^2} $', 132, 37),
    ('$  P^2 \\propto R^3  $', 76, 18),
    ('\\begin{align*} \nM_{\\rm Moon} &amp;= 7.348 \\times 10^{22} \\, {\\rm kg}\\\\\nM_{\\rm Sun} &amp;= 1.99 \\times 10^{30} \\, {\\rm kg}\\\\\nD_{\\rm Earth-Moon} &amp;= 3.844 \\times 10^{5} \\, {\\rm km}\\\\\nD_{\\rm Earth-Sun} &amp;= 1.498 \\times 10^{8} \\, {\\rm km}\\\\\n \\end{align*}', 271, 116),
    ('$  \\dfrac {M_{\\rm Moon}}{(D_{\\rm Earth-Moon})^3} \\quad {\\rm and} \\quad \\dfrac {M_{\\rm Sun}}{(D_{\\rm Earth-Sun})^3}  $', 331, 50),
    ('$  6{}^1\\!H^+ \\to\\ {}^4\\!He^{++}+ 2 {}^1\\!H^{<ins>} + 2e^</ins> + 2\\nu + 2\\gamma   $', 374, 22),
    ('$ v_{\\rm esc} = \\sqrt{2 G M/ R}  $', 156, 26),
    ('$ 6 ^{1}H^{+} \\rightarrow ^{4}He^{++} + 2 ^{1}H^{+} + 2e^{+} + 2\\nu + 2\\gamma $', 378, 22),
]
MANGLED = REAL_ALTS[17][0]
TEX = "http://astronomy.swin.edu.au/cms/sao/files/tex/"


def teximage(alt, w=120, h=20, sha="0123456789abcdef0123456789abcdef01234567"):
    return f'<img class="teximage" src="{TEX}{sha}.png" alt="{alt}" width="{w}" height="{h}" loading="lazy">'


class Encoding(unittest.TestCase):
    def test_round_trip(self):
        for latex in [r"\frac{1}{2}", r"a & b % c + d # e ? f / g \h {i}", r"P^2 \propto a^3"]:
            self.assertEqual(B.eq_decode(B.eq_encode(latex)), latex)

    def test_known_vectors_match_canvas(self):
        self.assertEqual(B.eq_encode(r"\frac{1}{2}"), "%255Cfrac%257B1%257D%257B2%257D")
        self.assertEqual(B.eq_encode(r"\pi = 3.14x"), "%255Cpi%2520%253D%25203.14x")   # Canvas editor's form

    def test_tag_is_exactly_the_canvas_editor_form(self):
        self.assertEqual(B.eq_tag(r"a<b \& \text{\"x\"}", "fullpage"),
                         '<img class="equation_image" title="a&lt;b \\&amp; \\text{\\&quot;x\\&quot;}" '
                         'src="/equation_images/a%253Cb%2520%255C%2526%2520%255Ctext%257B%255C%2522x%255C%2522%257D?scale=1" '
                         'alt="LaTeX: a&lt;b \\&amp; \\text{\\&quot;x\\&quot;}" '
                         'data-equation-content="a&lt;b \\&amp; \\text{\\&quot;x\\&quot;}" data-ignore-a11y-check="" />')

    def test_previews_use_an_absolute_src(self):
        self.assertIn('src="/equation_images/', B.eq_tag("x", "fullpage"))
        for mode in ("mockup", "redline"):
            self.assertIn(f'src="https://{B.CANVAS_HOST}/equation_images/', B.eq_tag("x", mode))


class CleanLatex(unittest.TestCase):
    def test_all_real_alts_except_the_mangled_one_clean(self):
        for alt, w, h in REAL_ALTS:
            latex, problem = B.clean_latex(alt)
            if alt is MANGLED:
                self.assertIn("HTML markup", problem)
            else:
                self.assertIsNone(problem, alt)
                self.assertNotIn("$", latex)
                self.assertTrue(latex.isascii())

    def test_align_alt_with_entities_and_newlines(self):
        latex, problem = B.clean_latex(REAL_ALTS[15][0])
        self.assertIsNone(problem)
        self.assertTrue(latex.startswith(r"\begin{align*} M_{\rm Moon} &= 7.348"))
        self.assertNotIn("\n", latex)
        self.assertNotIn("&amp;", latex)

    def test_entity_and_unicode_forms_agree(self):
        forms = ["$ c = 3 &times; 10^8 $", "$ c = 3 \u00d7 10^8 $", "$ c = 3 \\times 10^8 $"]
        self.assertEqual({B.clean_latex(f)[0] for f in forms}, {r"c = 3 \times 10^8"})
        self.assertEqual(B.clean_latex("$ x&nbsp;=&nbsp;1 $")[0], B.clean_latex("$ x\u00a0=\u00a01 $")[0])

    def test_refusals(self):
        cases = {"$ \u03b1 + 1 $": "non-ASCII", "$ a $ and $ b $": "more than one", "$ \\frac{1}{2 $": "braces",
                 "$  $": "no LaTeX", MANGLED: "markup"}
        for alt, word in cases.items():
            with self.subTest(alt=alt):
                self.assertIn(word, B.clean_latex(alt)[1])

    def test_single_backslash_in_spec_json_is_caught(self):
        spec_value = json.loads('"\\frac{1}{2}"')          # what "\frac{1}{2}" in a JSON file becomes
        latex, problem = B.clean_latex(spec_value, "spec")
        self.assertIsNone(latex)
        self.assertIn("backslash twice", problem)
        self.assertEqual(B.clean_latex(json.loads('"\\\\frac{1}{2}"'), "spec"), (r"\frac{1}{2}", None))

    def test_escaped_dollar_and_braces_allowed(self):
        self.assertEqual(B.clean_latex(r"\$5 \{x\}", "spec"), (r"\$5 \{x\}", None))

    def test_suggested_repair_of_the_mangled_alt(self):
        self.assertEqual(B.suggest_latex(MANGLED),
                         r"6{}^1\!H^+ \to\ {}^4\!He^{++}+ 2 {}^1\!H^{+} + 2e^+ + 2\nu + 2\gamma")


class Detection(unittest.TestCase):
    def test_mangled_tag_is_one_tag_with_its_whole_alt(self):
        html_ = f"<p>{teximage(MANGLED, 374, 22)} after</p>"
        tags = B.IMG_TAG.findall(html_)
        self.assertEqual(len(tags), 1)
        attrs = B.img_attrs(tags[0])
        self.assertEqual(attrs["alt"], MANGLED)
        self.assertEqual((attrs["width"], attrs["height"]), ("374", "22"))

    def test_tag_with_a_redline_sentinel_inside(self):
        tag = '<img src="a.png" <!--rl:3:ins-->alt="x" />'
        self.assertEqual(B.IMG_TAG.findall(f"<p>{tag}</p>"), [tag])
        self.assertEqual(B.img_attrs(tag)["alt"], "x")

    def test_matcher_no_longer_leaks_attribute_text(self):
        text = B._norm_index(f"<p>Before {teximage(MANGLED)} after.</p>")[0]
        self.assertEqual(text, "Before after.")

    def test_matcher_unaffected_by_apostrophes_in_comments(self):
        text = B._norm_index("<p>One <!-- it's here --> two, and Kepler's law.</p>")[0]
        self.assertEqual(text, "One two, and Kepler's law.")

    def test_bitmap_and_equation_detection(self):
        self.assertTrue(B.is_bitmap_equation(B.img_attrs(teximage("$x$"))))
        self.assertTrue(B.is_bitmap_equation({"src": "https://astronomy.swin.edu.au/cms/sao/files/tex/"
                                                     "e24560e5803ce576ce1f05f5a98627ccdb9415d4.png"}))
        self.assertFalse(B.is_bitmap_equation({"src": "viewer/files/photo.jpg", "class": "x"}))
        eq = B.img_attrs(B.eq_tag("x", "fullpage"))
        self.assertTrue(B.is_equation_image(eq))
        self.assertFalse(B.is_bitmap_equation(eq))

    def test_shape_rule_on_real_sizes(self):
        self.assertTrue(all(E.shape_candidate(w, h) for _, w, h in REAL_ALTS))      # incl. 271x116
        self.assertFalse(E.shape_candidate(438, 438))                              # a photo
        self.assertTrue(E.shape_candidate(639, 100))                               # the banner: review only
        self.assertFalse(E.shape_candidate(None, 20))


class CheckEquationTag(unittest.TestCase):
    def test_consistent_tags_pass(self):
        for mode in ("fullpage", "mockup"):
            self.assertIsNone(B.check_equation_tag(B.img_attrs(B.eq_tag(r"\frac{a}{b}", mode))))

    def test_tampering_is_caught(self):
        good = B.eq_tag(r"P^2 \propto a^3", "fullpage")
        cases = {
            "alt": good.replace('alt="LaTeX: P^2', 'alt="LaTeX: Q^2'),
            "title": good.replace('title="P^2', 'title="Q^2'),
            "encode": good.replace("P%255E2", "Q%255E2"),
            "data-equation-content": good.replace(' data-equation-content="P^2 \\propto a^3"', ''),
            "points at": good.replace('src="/equation_images', 'src="https://elsewhere.example/equation_images'),
            "not a Canvas": good.replace('/equation_images/', '/files/'),
        }
        for word, tag in cases.items():
            with self.subTest(word=word):
                self.assertIn(word, B.check_equation_tag(B.img_attrs(tag)))


class Verify(unittest.TestCase):
    def fetch(self, code, ctype="image/svg+xml", body=b"<svg></svg>"):
        def f(url):
            self.url = url
            return code, ctype, body
        return f

    def test_outcomes(self):
        self.assertEqual(E.verify("x", self.fetch(200))[0], True)
        self.assertEqual(E.verify("x", self.fetch(200, body=b"<svg><merror/></svg>"))[0], False)
        self.assertEqual(E.verify("x", self.fetch(200, body=b'<svg data-mjx-error="x"></svg>'))[0], False)
        self.assertEqual(E.verify("x", self.fetch(422, "text/html", b""))[:2], (False, 422))
        self.assertEqual(E.verify("x", self.fetch(200, "text/html"))[0], False)
        self.assertEqual(E.verify("x", self.fetch(503))[0], None)

    def test_network_error_is_not_a_failure(self):
        def down(url):
            raise OSError("no route to host")
        ok, code, detail = E.verify("x", down)
        self.assertIsNone(ok)
        self.assertIn("could not reach", detail)

    def test_exact_url(self):
        E.verify(r"\frac{1}{2}", self.fetch(200))
        self.assertEqual(self.url, f"https://{B.CANVAS_HOST}/equation_images/%255Cfrac%257B1%257D%257B2%257D?scale=1")


class Cache(unittest.TestCase):
    def test_checked_once_refreshable_and_errors_not_cached(self):
        calls = []
        def fetch(url):
            calls.append(url)
            if "bad" in url:
                return 422, "text/html", b""
            if "down" in url:
                raise OSError("offline")
            return 200, "image/svg+xml", b"<svg/>"
        with Project():
            os.remove(E.cache_path())
            code, cache = quiet(E.verify_all, ["good", "bad", "down", "good"], False, fetch)[0]
            self.assertEqual(code, 1)
            self.assertEqual(len(calls), 3)                       # "good" asked once
            self.assertEqual({k: v["ok"] for k, v in E.load_cache().items()}, {"good": True, "bad": False})
            quiet(E.verify_all, ["good"], False, fetch)
            self.assertEqual(len(calls), 3)                       # from the cache
            quiet(E.verify_all, ["good"], True, fetch)
            self.assertEqual(len(calls), 4)                       # --refresh
            self.assertFalse(os.path.exists(E.cache_path() + ".tmp"))

    def test_cache_for_another_host_is_ignored(self):
        with Project():
            with open(E.cache_path(), "w") as f:
                json.dump({"host": "other.instructure.com", "equations": {"x": {"ok": True}}}, f)
            self.assertEqual(E.load_cache(), {})
            self.assertEqual(E.status("x", E.load_cache()), "unverified")


class ApplyEquations(unittest.TestCase):
    PAGE = (f"<p>Escape speed: {teximage(REAL_ALTS[18][0], 156, 26, '13f64252e7b8afda1360658bb9a7479aeb030c0f')}</p>"
            f"<p>Twice: {teximage('$ x $', sha='aaaa000000000000000000000000000000000000')} and "
            f"{teximage('$ x $', sha='aaaa000000000000000000000000000000000000')}</p>")

    def run_eq(self, entries, page=None):
        report, notes = [], []
        c = B.apply_equations(page or self.PAGE, {"equations": entries}, "fullpage", B.Plain(), report, notes)
        return c, report, notes

    def test_explicit_entry_converts_and_notes(self):
        c, report, notes = self.run_eq([{"img": "tex/13f64252", "latex": r"v_{\rm esc} = \sqrt{2 G M/ R}"}])
        self.assertEqual(report, [])
        self.assertIn('data-equation-content="v_{\\rm esc} = \\sqrt{2 G M/ R}"', c)
        self.assertNotIn("13f64252", c)
        self.assertIn("converted 1", notes[0])
        self.assertIn("tex/aaaa0000", notes[1])                   # the other bitmap is still an image

    def test_expect_must_match(self):
        _, report, _ = self.run_eq([{"img": "tex/aaaa0000", "latex": "x"}])
        self.assertIn("matched 2 image(s), expected 1", report[0][0])
        c, report, _ = self.run_eq([{"img": "tex/aaaa0000", "latex": "x", "expect": 2}])
        self.assertEqual(report, [])
        self.assertEqual(c.count('class="equation_image"'), 2)

    def test_bad_entries_are_reported(self):
        _, report, _ = self.run_eq([{"img": "tex/13f64252"}])
        self.assertIn("needs \"img\" and one of", report[0][0])
        _, report, _ = self.run_eq([{"img": "tex/13f64252", "latex": json.loads('"\\nu"')}])
        self.assertIn("backslash twice", report[0][0])

    def test_an_existing_equation_can_be_corrected(self):
        page = "<p>" + B.eq_tag("l_{sp}", "fullpage") + "</p>"
        c, report, _ = self.run_eq([{"img": "l_%257Bsp", "latex": "I_{sp}"}], page)
        self.assertEqual(B.page_equations(c), ["I_{sp}"])


class Placeholders(unittest.TestCase):
    def test_expanded_in_content_fields(self):
        spec = {"outdated": [{"quote": "q", "fix": "law [[eq: P^2 \\propto a^3]] holds"}],
                "additions": [{"anchor": "a", "what": "[[eq: E = mc^2]]"}], "raw": [{"find": "f", "replace": "[[eq: x]]"}],
                "objectives": ["Use [[eq: F = ma]]."], "self_checks": [{"q": "Why [[eq: a]]?", "a": "Because [[eq: b]]."}]}
        report = []
        out = B.expand_eq(spec, "fullpage", report)
        self.assertEqual(report, [])
        text = json.dumps(out)
        self.assertNotIn("[[eq:", text)
        self.assertEqual(text.count('class=\\"equation_image\\"'), 6)
        self.assertIn("[[eq:", json.dumps(spec))                  # the original spec is untouched

    def test_refused_in_locators(self):
        report = []
        B.expand_eq({"outdated": [{"quote": "law [[eq: x]]", "fix": "y"}], "remove_li": ["[[eq: z]]"]}, "fullpage", report)
        self.assertEqual(len(report), 2)
        self.assertTrue(all("invisible to anchors" in r[0] for r in report))

    def test_bad_latex_in_placeholder_is_reported(self):
        report = []
        B.expand_eq({"additions": [{"anchor": "a", "what": "[[eq: \u03b1]]"}]}, "fullpage", report)
        self.assertIn("non-ASCII", report[0][0])

    def test_placeholder_where_it_is_not_expanded_stops_the_build(self):
        with Project() as p:
            cfg = p.load(p.cfg("europa-ocean")); cfg["hero"]["hook"] = "Kepler: [[eq: P^2 \\propto a^3]]"
            p.dump(p.cfg("europa-ocean"), cfg)
            rc, out = quiet(build_page.build, "1", "europa-ocean", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn("placeholder left unexpanded", out)


class FinaliseAndBuild(unittest.TestCase):
    def test_finalise_leaves_equation_images_alone(self):
        tag = B.eq_tag(r"x - y -- z", "fullpage")
        page = f"<p>{tag}</p>"
        self.assertEqual(B.finalise(page, {"uk_spelling": True}), page)
        self.assertIn('style="border-radius', B.finalise_figures('<p><img src="a.png" alt="a" /></p>'))

    def test_fixture_page_converts_in_every_mode(self):
        with Project() as p:
            for mode in ("mockup", "fullpage"):
                rc, out = quiet(build_page.build, "1", "jupiter", mode)
                self.assertEqual(rc, 0, out)
                self.assertIn("equations: converted 4, typed 1 symbol(s) as text", out)
            full = p.read(p.full("jupiter")); mock = p.read(p.mock("jupiter"))
            self.assertNotIn("teximage", full)
            self.assertEqual(full.count('src="/equation_images/'), 5)                  # 4 converted + 1 [[eq:]]
            self.assertEqual(mock.count(f'src="https://{B.CANVAS_HOST}/equation_images/'), 5)
            self.assertIn("cold (~110 K)", full)                                     # the symbol, typed
            self.assertNotIn("Pictures/15e3d98e", full)                              # the Canvas-hosted picture

    def test_known_failed_latex_stops_the_build(self):
        with Project() as p:
            cache = p.load("_work/equations_verified.json")
            cache["equations"]["c = 3 \\times 10^8"] = {"ok": False, "status": 422, "detail": "HTTP 422"}
            p.dump("_work/equations_verified.json", cache)
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn("could not render", out)

    def test_live_and_export_equations_must_agree(self):
        with Project() as p:
            live = p.read(p.live("jupiter")).replace("<p>The proton chain in the Sun runs:</p>",
                                                     "<p>The proton chain in the Sun runs:</p><p>" +
                                                     B.eq_tag("E = mc^2", "fullpage") + "</p>")
            p.write(p.live("jupiter"), live)
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 1)
            self.assertIn("the live page gives 6 equation(s) and the export 5", out)

    def test_unverified_equations_get_a_note(self):
        with Project():
            os.remove(E.cache_path())
            rc, out = quiet(build_page.build, "1", "jupiter", "fullpage")
            self.assertEqual(rc, 0, out)
            self.assertIn("not yet verified", out)


class Sweep(unittest.TestCase):
    def test_reports_and_drafts_entries(self):
        with Project() as p:
            spec = p.load(p.spec("jupiter")); spec.pop("equations"); p.dump(p.spec("jupiter"), spec)
            rc, out = quiet(E.sweep, "1", "jupiter")
            self.assertEqual(rc, 1)                                   # bitmaps not yet in the spec
            self.assertIn("[READY] tex/13f64252 156x26", out)
            self.assertIn("[NEEDS LATEX] tex/cbf878a2", out)
            self.assertIn("(suggested repair)", out)
            snippet = out[out.index('"equations": ') + len('"equations": '):]
            entries = json.loads(snippet[:snippet.rindex("]") + 1])
            self.assertEqual([e["img"] for e in entries],
                             ["tex/13f64252", "tex/aaaa1111", "tex/cbf878a2", "tex/f6d69be4", "files/1007"])
            self.assertIn("_check", entries[2])
            self.assertEqual(entries[1]["latex"], r"c = 3 \times 10^8")
            self.assertEqual(entries[3], {"img": "tex/f6d69be4", "text": "~"})       # a symbol is typed
            self.assertEqual(entries[4]["latex"], r"M_{Jeans} \propto \sqrt{\frac{T^3}{\rho}}")
            self.assertIn("[READY, type it as text: ~] tex/f6d69be4", out)
            self.assertIn("PICTURE that still displays, alt is raw LaTeX; READY] files/1007", out)

    def test_clean_when_every_bitmap_is_in_the_spec(self):
        with Project():
            rc, out = quiet(E.sweep, "1", "jupiter")
            self.assertEqual(rc, 0, out)
            self.assertNotIn('"equations": ', out)

    def test_draft_counts_repeats(self):
        items = E.scan(ApplyEquations.PAGE)
        entries = E.draft_entries(items)
        self.assertEqual(entries[1], {"img": "tex/aaaa0000", "latex": "x", "expect": 2})


if __name__ == "__main__":
    unittest.main()
