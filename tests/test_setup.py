"""A copy set up for a real course: its own settings must not break the tests, and the setup scripts
behave like the rest (found while checking the GitHub page for 1.1)."""
import json, os, shutil, sys, tempfile, unittest
from util import B, HERE, Project, TEST_CANVAS_HOST, TEST_EXPORT_REL, quiet, run_main
import extract_pages, harness

EXPORT = os.path.join(HERE, "fixtures", "export", "viewer", "course-data.js")


class Settings(unittest.TestCase):
    def test_a_courses_own_settings_are_pinned_for_the_tests(self):
        self.assertEqual((B.CANVAS_HOST, B.EXPORT_REL), (TEST_CANVAS_HOST, TEST_EXPORT_REL))

    def test_the_harness_replaces_the_module_registry_on_one_line_or_many(self):
        for registry in ('MODULES = {"3": {"slug": "module-3", "deliver": "Module-3-Stars"}}',
                         'MODULES = {\n    # "1": {"slug": "module-1", "deliver": "M1"},\n}',
                         'MODULES = {\n    "1": {"slug": "a", "deliver": "b",\n          "light_touch": ["x"]},\n}'):
            src = f'BASE = "/x"\n{registry}\n\ndef paths(mod):\n    return {{\n        "slug": 1,\n    }}\n'
            out = harness.replace_modules(src)
            self.assertIn("MODULES = " + harness.MODULES + "\n", out)
            self.assertIn("def paths(mod):", out)                   # nothing after the registry is lost


class ExtractPages(unittest.TestCase):
    def test_a_relative_folder_is_taken_from_the_project(self):
        with Project() as p:
            saved, extract_pages.EXPORT = extract_pages.EXPORT, EXPORT
            cwd = os.getcwd()
            try:
                os.chdir(HERE)                                      # anywhere but the project
                run_main(extract_pages, ["Module 1", "_work/extracted"])
            finally:
                os.chdir(cwd)
                extract_pages.EXPORT = saved
            self.assertTrue(os.path.exists(p.path("_work/extracted/gravity-and-orbits.html")))
            self.assertFalse(os.path.exists(os.path.join(HERE, "_work")))


def _page(n, title):
    return {"id": n, "type": "WikiPage", "title": title, "content": f"<p>{title}</p>"}


class ExtractByModuleOrHeading(unittest.TestCase):
    """A fortnight is a Canvas module, or a heading inside one (one module holding every fortnight)."""
    COURSE = {"title": "Test course", "modules": [
        {"name": "Module 1 - Weeks 1&2", "items": [_page(1, "Weeks 1&2 - Overview"), _page(2, "Topic 1: Orbits")]},
        {"name": "Module 10 - Weeks 19&20", "items": [_page(3, "Topic 10: Late")]},
        {"name": "Learning Materials", "items": [
            {"type": "ContextModuleSubHeader", "title": "Weeks 1&2: Basics"}, _page(4, "Topic 0: Basics"),
            {"type": "ContextModuleSubHeader", "title": "Weeks 3&4: Stars"}, _page(5, "Topic 2: Stars"),
            {"type": "ContextModuleSubHeader", "title": "Further reading", "indent": 1},  # inside Weeks 3&4
            _page(6, "Topic 2: Spectra"),
            {"type": "ContextModuleSubHeader", "title": "Weeks 5&6: Galaxies"}, _page(7, "Topic 3: Galaxies"),
            {"type": "ContextModuleSubHeader", "title": "Weeks 7&8: Later"}]},     # no pages yet
        {"name": "Assignment Information", "items": [
            _page(8, "General Project Information"),
            {"type": "ContextModuleSubHeader", "title": "Project B"}, _page(9, "General Project Information")]},
    ]}

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="cmt-extract-"))
        export = os.path.join(self.tmp, "course-data.js")
        with open(export, "w", encoding="utf-8") as f:
            f.write("window.COURSE_DATA = " + json.dumps(self.COURSE) + ";")
        self.saved, extract_pages.EXPORT = extract_pages.EXPORT, export

    def tearDown(self):
        extract_pages.EXPORT = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def extract(self, name):
        out = os.path.join(self.tmp, "out")
        rc, text = quiet(extract_pages.main, [name, out])
        return rc, text, sorted(os.listdir(out)) if os.path.isdir(out) else None

    def test_a_heading_takes_only_its_own_pages(self):
        rc, text, files = self.extract("Weeks 3&4")                 # a sub-heading inside does not end it
        self.assertEqual(rc, 0, text)
        self.assertEqual(files, ["manifest.json", "topic-2-spectra.html", "topic-2-spectra.txt",
                                 "topic-2-stars.html", "topic-2-stars.txt"])
        manifest = B.load_json(os.path.join(self.tmp, "out", "manifest.json"))
        self.assertEqual({m["heading"] for m in manifest}, {"Weeks 3&4: Stars"})

    def test_module_1_is_not_module_10(self):
        rc, text, files = self.extract("Module 1")
        self.assertEqual(rc, 0, text)
        self.assertIn("topic-1-orbits.html", files)
        self.assertNotIn("topic-10-late.html", files)

    def test_more_than_one_match_or_none_is_refused_and_nothing_written(self):
        rc, text, files = self.extract("Weeks 1&2")                 # a module and a heading
        self.assertEqual((rc, files), (1, None))
        self.assertIn('module "Module 1 - Weeks 1&2"', text)
        self.assertIn('heading "Weeks 1&2: Basics" (in module "Learning Materials")', text)
        rc, text, files = self.extract("Weeks 9&10")
        self.assertEqual((rc, files), (1, None))
        self.assertIn("nothing in the export is called", text)
        rc, text, files = self.extract("Weeks 7&8")                 # a heading with no pages yet
        self.assertEqual((rc, files), (1, None))
        self.assertIn("has no pages", text)

    def test_an_exact_name_always_wins(self):
        d = {"modules": [{"name": "Weeks 1&2", "items": []},
                         {"name": "L", "items": [{"type": "ContextModuleSubHeader", "title": "Weeks 1&2: Basics"}]}]}
        sec, why = extract_pages.select(d, "weeks 1&2")
        self.assertEqual(sec[:2], ("module", "Weeks 1&2"), why)
        rc, text, files = self.extract("learning materials")
        self.assertEqual(rc, 0, text)
        self.assertEqual(len([f for f in files if f.endswith(".html")]), 4)

    def test_pages_left_from_a_wider_extraction_are_refused(self):
        self.assertEqual(self.extract("Learning Materials")[0], 0)  # every fortnight, by mistake
        before = self.extract("Learning Materials")[2]              # the same again is fine
        rc, text, files = self.extract("Weeks 3&4")
        self.assertEqual(rc, 1)
        self.assertIn("topic-0-basics.html, topic-3-galaxies.html", text)
        self.assertEqual(files, before)                              # nothing written

    def test_a_module_and_a_heading_with_one_name(self):
        H = "ContextModuleSubHeader"
        d = {"modules": [{"name": "Weeks 1&2", "items": [{"type": H, "title": "Weeks 1&2"}, _page(1, "A")]}]}
        sec, note = extract_pages.select(d, "Weeks 1&2")              # the same pages: one choice
        self.assertEqual(sec[0], "module")
        self.assertIn("hold the same pages; took the module", note)
        d["modules"][0]["items"].insert(0, _page(2, "Welcome"))       # the module holds more: the module
        sec, note = extract_pages.select(d, "Weeks 1&2")
        self.assertEqual(([p["title"] for p in sec[3]], note.endswith("took the module")), (["Welcome", "A"], True))
        d["modules"].append({"name": "Weeks 1&2", "items": [_page(3, "B")]})   # two modules: no choice
        self.assertIsNone(extract_pages.select(d, "Weeks 1&2")[0])

    def test_where_a_heading_stops_is_shown(self):
        H = "ContextModuleSubHeader"
        course = {"modules": [{"name": "LM", "items": [
            {"type": H, "title": "Weeks 5&6: Geology"}, _page(1, "Topic A"),
            {"type": H, "title": "Readings"}, _page(2, "Topic B")]}]}       # a sub-heading at the same level
        with open(extract_pages.EXPORT, "w", encoding="utf-8") as f:
            f.write("window.COURSE_DATA = " + json.dumps(course) + ";")
        rc, text, files = self.extract("Weeks 5&6")
        self.assertEqual(rc, 0, text)
        self.assertIn('1 page(s), up to the heading "Readings" (the next at its level): check that', text)
        shutil.rmtree(os.path.join(self.tmp, "out"))
        rc, text, files = self.extract("Readings")
        self.assertIn("1 page(s), to the end of the module", text)

    def test_a_title_that_gives_no_file_name(self):
        with open(extract_pages.EXPORT, "w", encoding="utf-8") as f:
            f.write("window.COURSE_DATA = " + json.dumps({"modules": [{"name": "M", "items": [_page(1, "Ωμέγα")]}]}) + ";")
        rc, text, files = self.extract("M")
        self.assertEqual((rc, files), (1, None))
        self.assertIn('Refused: in module "M", the title "Ωμέγα" gives an empty file name', text)
        self.assertTrue(text.strip().endswith("Nothing was written."))

    def test_a_missing_or_blank_name_prints_the_usage(self):
        for args in ([], ["Weeks 3&4"], ["  ", "out"]):
            rc, text = quiet(extract_pages.main, args)
            self.assertEqual(rc, 2, args)
            self.assertIn("Usage:", text)

    def test_two_pages_with_one_file_name_are_refused(self):
        rc, text, files = self.extract("Assignment Information")
        self.assertEqual((rc, files), (1, None))
        self.assertIn('general-project-information.html <- "General Project Information" / "General Project Information"', text)
        rc, text, files = self.extract("Project B")                 # one of them, under its own heading
        self.assertEqual(rc, 0, text)


if __name__ == "__main__":
    unittest.main()
