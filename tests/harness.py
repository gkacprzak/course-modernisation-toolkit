#!/usr/bin/env python3
"""End-to-end harness: run a toolkit's command-line scripts on the fixture project, collect every output.

Usage:  python3 tests/harness.py <scripts_dir> <out_dir>

Copies <scripts_dir> and tests/fixtures/project into a throwaway folder, points the copy's BASE and
MODULES at it, then for every fixture page runs: build (mockup), build (fullpage), attach_refs and
build_redline, and finally gate + progress for the module. Every output page and a log of each command
(exit code + output, with the temp path replaced by <BASE>) are copied into <out_dir>.

It only uses the command-line interface, so it works on the ORIGINAL toolkit (to capture the goldens
in tests/goldens/original/) and on this one (to compare against them, see test_pipeline.py).
"""
import os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "project")
KEYS = ["jupiter", "europa-ocean"]
MODULES = '{"1": {"slug": "module-1", "deliver": "Module-1-Test"}}'
DELIVER = "Module-1-Test"


def replace_modules(s):
    """Swap the MODULES = {...} registry (on one line or many) for the fixture's, matching its braces."""
    m = re.search(r'^MODULES = \{', s, re.M)
    depth, i = 0, m.end() - 1
    while True:
        depth += {"{": 1, "}": -1}.get(s[i], 0)
        if depth == 0:
            break
        i += 1
    return s[:m.start()] + 'MODULES = ' + MODULES + s[i + 1:]


def configure(scripts, base):
    """Point a copied build_lib.py at the throwaway project (the two constants a user edits by hand)."""
    p = os.path.join(scripts, "build_lib.py")
    with open(p, encoding="utf-8") as f:
        s = f.read()
    s = re.sub(r'^BASE = .*$', lambda m: f'BASE = {base!r}', s, count=1, flags=re.M)
    s = replace_modules(s)
    # the course settings a user edits: pinned to the values the snapshots were made with
    s = re.sub(r'^CANVAS_HOST = .*$', 'CANVAS_HOST = "swinburne.instructure.com"', s, count=1, flags=re.M)
    s = re.sub(r'^EXPORT_REL = .*$', 'EXPORT_REL = "../../../YOUR-CANVAS-EXPORT-FOLDER/viewer/files/"', s, count=1, flags=re.M)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def run(base, log, *args):
    cp = subprocess.run([sys.executable, "-B", *args], cwd=base, capture_output=True, text=True)
    out = (cp.stdout + cp.stderr).replace(base, "<BASE>")
    log.append(f"$ {' '.join(args)}\nexit={cp.returncode}\n{out}")
    return cp.returncode


def keep(base, rel, out_dir, name):
    src = os.path.join(base, rel)
    if os.path.exists(src):
        shutil.copyfile(src, os.path.join(out_dir, name))


def collect(scripts_src, out_dir):
    """Run the whole pipeline; return the list of log entries. Outputs land in out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.realpath(tempfile.mkdtemp(prefix="cmt-harness-"))
    try:
        shutil.copytree(FIXTURE, base, dirs_exist_ok=True)
        shutil.copytree(scripts_src, os.path.join(base, "scripts"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        configure(os.path.join(base, "scripts"), base)
        log = []
        for k in KEYS:
            full = f"{DELIVER}/full-page/{k}--FULL-PAGE.html"
            mock = f"{DELIVER}/mockups/{k}--MIDDLE-GROUND.html"
            run(base, log, "scripts/build_page.py", "1", k)
            keep(base, mock, out_dir, f"{k}--MIDDLE-GROUND.built.html")
            run(base, log, "scripts/build_page.py", "1", k, "fullpage")
            keep(base, full, out_dir, f"{k}--FULL-PAGE.built.html")
            run(base, log, "scripts/attach_refs.py", "1", k)
            keep(base, mock, out_dir, f"{k}--MIDDLE-GROUND.html")
            keep(base, full, out_dir, f"{k}--FULL-PAGE.html")
            run(base, log, "scripts/build_redline.py", "1", k)
            keep(base, f"{DELIVER}/changes-highlighted/{k}--CHANGES.html", out_dir, f"{k}--CHANGES.html")
        if os.path.exists(os.path.join(base, "scripts", "equations.py")):   # 1.2 and later
            run(base, log, "scripts/equations.py", "sweep", "1")
            run(base, log, "scripts/equations.py", "review", "1")
            keep(base, f"{DELIVER}/changes-highlighted/equations.html", out_dir, "equations.html")
        run(base, log, "scripts/gate.py", "1")
        run(base, log, "scripts/progress.py")
        with open(os.path.join(out_dir, "log.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(log))
        return log
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    collect(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]))
    print(f"wrote outputs to {sys.argv[2]}")
