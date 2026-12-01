"""progress.py sees every page (started or not) and only calls a page DONE when it really is."""
import unittest
from util import B, Project, quiet, run_main
import attach_refs, build_page, gate, progress


def build_all(key):
    for mode in ("mockup", "fullpage"):
        rc, out = quiet(build_page.build, "1", key, mode)
        assert rc == 0, out


def stages(p):
    summary, _ = quiet(progress.run, ["1"])
    return {s["key"]: s for s in summary["pages"]}, summary


class Progress(unittest.TestCase):
    def test_unstarted_drop_zone_page_is_listed(self):
        with Project() as p:
            p.write(p.live("saturn"), "")
            p.write(p.live("uranus"), "<p>pasted, nothing authored yet</p>")
            st, summary = stages(p)
            self.assertEqual(st["saturn"]["stage"], "AWAITING PASTE")
            self.assertEqual(st["saturn"]["live"], "empty")
            self.assertEqual(st["uranus"]["stage"], "TODO")
            self.assertIsNotNone(summary["next"])

    def test_build_config_live_name_is_not_double_counted(self):
        with Project() as p:
            cfg = p.load(p.cfg("jupiter")); cfg["live"] = "1-jupiter"; p.dump(p.cfg("jupiter"), cfg)
            p.write(p.live("1-jupiter"), p.read(p.live("jupiter")))
            st, _ = stages(p)
            self.assertIn("jupiter", st)
            self.assertNotIn("1-jupiter", st)
            self.assertEqual(st["jupiter"]["live"], "y")

    def test_refs_not_attached_is_not_done(self):
        with Project() as p:
            build_all("jupiter")
            st, _ = stages(p)
            self.assertEqual(st["jupiter"]["stage"], "BUILT, refs not attached")
            run_main(attach_refs, ["1", "jupiter"])
            st, _ = stages(p)
            self.assertEqual(st["jupiter"]["stage"], "DONE")

    def test_everything_done_says_nothing_outstanding(self):
        with Project() as p:
            for k in ("jupiter", "europa-ocean"):
                build_all(k)
                run_main(attach_refs, ["1", k])
            st, summary = stages(p)
            self.assertEqual(summary["done"], 2)
            self.assertIsNone(summary["next"])

    def test_light_touch_pages_are_not_counted(self):
        with Project() as p:
            p.write(p.live("weeks-1-2-overview"), "")
            B.MODULES["1"]["light_touch"] = ["weeks-1-2-overview"]
            try:
                st, summary = stages(p)
            finally:
                B.MODULES["1"].pop("light_touch")
            self.assertNotIn("weeks-1-2-overview", st)
            self.assertEqual(summary["total"], 2)

    def test_an_empty_light_touch_page_is_not_awaiting_paste(self):
        with Project() as p:
            p.write(p.live("weeks-1-2-overview"), "")
            p.write(p.live("saturn"), "")
            B.MODULES["1"]["light_touch"] = ["weeks-1-2-overview"]
            try:
                _, out = run_main(progress, ["1"])
            finally:
                B.MODULES["1"].pop("light_touch")
            self.assertIn("(1 awaiting paste; 1 light-touch page(s) empty, which is fine)", out)


class Gate(unittest.TestCase):
    def test_refs_not_attached_fails(self):
        with Project() as p:
            build_all("jupiter")
            _, fails, _ = gate.check_page(p.path(p.full("jupiter")))
            self.assertTrue(any("none are attached" in f for f in fails), fails)
            run_main(attach_refs, ["1", "jupiter"])
            _, fails, _ = gate.check_page(p.path(p.full("jupiter")))
            self.assertEqual(fails, [])

    def test_whole_module_passes_after_attach(self):
        with Project() as p:
            for k in ("jupiter", "europa-ocean"):
                build_all(k)
                run_main(attach_refs, ["1", k])
            rc, out = run_main(gate, ["1"])
            self.assertEqual(rc, 0, out)



class GateEquations(unittest.TestCase):
    def built(self, p):
        build_all("jupiter")
        run_main(attach_refs, ["1", "jupiter"])
        return p.path(p.full("jupiter"))

    def test_verified_equations_pass(self):
        with Project() as p:
            _, fails, _ = gate.check_page(self.built(p))
            self.assertEqual([f for f in fails if "equation" in f], [])

    def test_unverified_fail_unless_allowed(self):
        import equations as E, os
        with Project() as p:
            path = self.built(p)
            os.remove(E.cache_path())
            _, fails, _ = gate.check_page(path)
            self.assertEqual(sum("not yet verified" in f for f in fails), 5)
            gate.ALLOW_UNVERIFIED_EQ = True
            try:
                _, fails, warns = gate.check_page(path)
            finally:
                gate.ALLOW_UNVERIFIED_EQ = False
            self.assertFalse(any("not yet verified" in f for f in fails))
            self.assertEqual(sum("not yet verified" in w for w in warns), 5)

    def test_failed_and_tampered_equations_fail(self):
        with Project() as p:
            path = self.built(p)
            cache = p.load("_work/equations_verified.json")
            cache["equations"]["c = 3 \\times 10^8"]["ok"] = False
            p.dump("_work/equations_verified.json", cache)
            _, fails, _ = gate.check_page(path)
            self.assertTrue(any("does not render in Canvas" in f for f in fails), fails)
            h = p.read(p.full("jupiter")).replace('alt="LaTeX: v_{\\rm esc}', 'alt="LaTeX: w_{\\rm esc}')
            p.write(p.full("jupiter"), h)
            _, fails, _ = gate.check_page(path)
            self.assertTrue(any("alt does not match" in f for f in fails), fails)

    def test_unconverted_bitmap_is_named_not_reported_as_missing_alt(self):
        with Project() as p:
            spec = p.load(p.spec("jupiter")); spec["equations"] = spec["equations"][:2]; p.dump(p.spec("jupiter"), spec)
            path = self.built(p)
            _, fails, _ = gate.check_page(path)
            self.assertTrue(any("bitmap equation tex/cbf878a2" in f for f in fails), fails)
            self.assertFalse(any("NO alt" in f for f in fails))

    def test_placeholder_relic_fails(self):
        with Project() as p:
            p.write("x--FULL-PAGE.html", "<p>Kepler [[eq: P^2]]</p>")
            _, fails, _ = gate.check_page(p.path("x--FULL-PAGE.html"))
            self.assertTrue(any("[[eq:" in f for f in fails), fails)


if __name__ == "__main__":
    unittest.main()
