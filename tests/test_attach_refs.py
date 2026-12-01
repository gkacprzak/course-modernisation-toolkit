"""attach_refs never writes a half-referenced page and cannot report false success on a re-run."""
import unittest
from util import Project, quiet, run_main
import attach_refs, build_page


def built(p, key="jupiter"):
    for mode in ("mockup", "fullpage"):
        rc, out = quiet(build_page.build, "1", key, mode)
        assert rc == 0, out


def attach(key="jupiter"):
    return run_main(attach_refs, ["1", key])


class AttachRefs(unittest.TestCase):
    def test_clean_attach_then_unchanged_rerun(self):
        with Project() as p:
            built(p)
            self.assertEqual(attach()[0], 0)
            first = p.read(p.full("jupiter"))
            rc, out = attach()
            self.assertEqual(rc, 0, out)
            self.assertIn("unchanged", out)
            self.assertEqual(p.read(p.full("jupiter")), first)

    def test_a_miss_writes_nothing_and_fails_every_time(self):
        with Project() as p:
            built(p)
            refs = p.load(p.refs("jupiter"))
            refs["refs"][0]["anchor"] = "a phrase that is not on the page"
            p.dump(p.refs("jupiter"), refs)
            before = p.read(p.full("jupiter"))
            for _ in range(2):
                rc, out = attach()
                self.assertEqual(rc, 1)
                self.assertIn("NOT WRITTEN", out)
            self.assertEqual(p.read(p.full("jupiter")), before)

    def test_reword_after_attach_is_caught_on_rerun(self):
        with Project() as p:
            built(p)
            attach()
            refs = p.load(p.refs("jupiter"))
            refs["refs"].append({"fact_id": "new", "anchor": "Body", "url": "https://doi.org/10.5555/new",
                                 "citation": "New, A. 2026, J, 1, 1"})
            p.dump(p.refs("jupiter"), refs)
            rc, out = attach()
            self.assertEqual(rc, 1)
            self.assertIn("out of date", out)
            self.assertIn("10.5555/new", out)

    def test_missing_full_page_fails(self):
        with Project():
            rc, out = attach()
            self.assertEqual(rc, 1)
            self.assertIn("MISSING", out)

    def test_marker_never_lands_inside_a_link(self):
        with Project() as p:
            built(p)
            refs = p.load(p.refs("jupiter"))
            refs["refs"] = [{"fact_id": "x", "anchor": "Jupiter has 95 confirmed moo",
                             "url": "https://doi.org/10.5555/x", "citation": "X, A. 2020, J, 1, 1"}]
            p.dump(p.refs("jupiter"), refs)
            self.assertEqual(attach()[0], 0)
            h = p.read(p.full("jupiter"))
            self.assertIn('>moons</a> <sup class="footnote">', h)


if __name__ == "__main__":
    unittest.main()
