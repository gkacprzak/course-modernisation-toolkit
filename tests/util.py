"""Shared test helpers: import the scripts as modules and run them against a throwaway fixture project."""
import contextlib, io, json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "scripts"))
FIXTURE = os.path.join(HERE, "fixtures", "project")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import build_lib as B          # the same module object the scripts import, so patches reach them all

# A user's copy has its own course settings in build_lib.py; the tests (and the snapshots in tests/goldens)
# are written for these values, so they are pinned here and a configured copy still passes.
TEST_CANVAS_HOST = "swinburne.instructure.com"
TEST_EXPORT_REL = "../../../YOUR-CANVAS-EXPORT-FOLDER/viewer/files/"
B.CANVAS_HOST, B.EXPORT_REL = TEST_CANVAS_HOST, TEST_EXPORT_REL

MODULES = {"1": {"slug": "module-1", "deliver": "Module-1-Test"}}


class Project:
    """A copy of tests/fixtures/project in a temp folder, with build_lib.BASE/MODULES pointed at it."""
    def __enter__(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="cmt-test-"))
        shutil.copytree(FIXTURE, self.base, dirs_exist_ok=True)
        self._saved = (B.BASE, dict(B.MODULES))
        B.BASE = self.base
        B.MODULES.clear(); B.MODULES.update(MODULES)
        return self

    def __exit__(self, *exc):
        B.BASE = self._saved[0]
        B.MODULES.clear(); B.MODULES.update(self._saved[1])
        shutil.rmtree(self.base, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.base, rel)

    def read(self, rel):
        return B.read_text(self.path(rel))

    def write(self, rel, text):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8") as f:
            f.write(text)

    def load(self, rel):
        return B.load_json(self.path(rel))

    def dump(self, rel, obj):
        self.write(rel, json.dumps(obj, indent=1, ensure_ascii=False))

    full = lambda self, k: f"Module-1-Test/full-page/{k}--FULL-PAGE.html"
    mock = lambda self, k: f"Module-1-Test/mockups/{k}--MIDDLE-GROUND.html"
    redline = lambda self, k: f"Module-1-Test/changes-highlighted/{k}--CHANGES.html"
    spec = lambda self, k: f"_work/specs/module-1/{k}.json"
    cfg = lambda self, k: f"_work/module-1/build_{k}.json"
    refs = lambda self, k: f"_work/module-1/refs/{k}.json"
    live = lambda self, k: f"_live-html/module-1/{k}.html"
    export = lambda self, k: f"_work/module-1/{k}.html"


def quiet(fn, *args, **kw):
    """Call fn with stdout captured. Returns (result, printed text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rv = fn(*args, **kw)
    return rv, buf.getvalue()


def run_main(module, argv):
    """Run a script module's main() (or __main__ body via a callable) with sys.argv set; capture stdout."""
    saved = sys.argv
    sys.argv = ["x"] + list(argv)
    try:
        return quiet(module.main)
    finally:
        sys.argv = saved
