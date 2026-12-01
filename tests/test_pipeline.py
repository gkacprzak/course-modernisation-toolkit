"""End to end through the command-line scripts: every step succeeds and the outputs match the snapshot.

The snapshot (tests/goldens/fixed/) is this toolkit's reviewed output for the fixture pages; the
original toolkit's output is kept beside it in tests/goldens/original/ for comparison. If you change
the engine ON PURPOSE, review the difference and refresh the snapshot with:
    python3 tests/harness.py scripts tests/goldens/fixed
"""
import os, shutil, tempfile, unittest
import harness
from util import SCRIPTS, HERE

GOLDEN = os.path.join(HERE, "goldens", "fixed")


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="cmt-pipeline-")
        cls.log = harness.collect(SCRIPTS, cls.out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_every_command_succeeds(self):
        for entry in self.log:
            self.assertIn("\nexit=0\n", entry, entry)

    def test_outputs_match_the_snapshot(self):
        names = sorted(os.listdir(GOLDEN))
        self.assertEqual(names, sorted(os.listdir(self.out)))
        for n in names:
            with self.subTest(file=n):
                with open(os.path.join(GOLDEN, n), encoding="utf-8") as f:
                    want = f.read()
                with open(os.path.join(self.out, n), encoding="utf-8") as f:
                    got = f.read()
                self.assertTrue(got == want, f"{n} differs from tests/goldens/fixed/ (see this file's docstring)")


if __name__ == "__main__":
    unittest.main()
