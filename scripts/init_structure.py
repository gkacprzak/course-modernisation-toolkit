#!/usr/bin/env python3
"""Auto-create the deliverable + working folder structure for every module in the registry.

Reads build_lib.MODULES (populated during the course-inspection/setup step) and creates every
folder each module needs, plus the shared _work/_live-html scaffolding. Safe + idempotent:
uses mkdir -p semantics, never deletes anything, prints what it made vs what already existed.

Usage:
  python3 scripts/init_structure.py          # create folders for all modules in the registry
  python3 scripts/init_structure.py --dry     # print what WOULD be created, make nothing

If MODULES is still empty, this prints the registry-shape reminder and exits without error, so
running it before the course is inspected is harmless.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lib as B

DRY = "--dry" in sys.argv

SHARED = [f"{B.BASE}/_work", f"{B.BASE}/_work/specs", f"{B.BASE}/_live-html"]
# per-module subfolders that every fortnight gets
PER_MODULE_KEYS = ["deliver", "full", "mock", "images", "live", "work", "specs", "refs", "imgmeta"]
# extra deliverable subfolders not in paths() but part of the standard layout
EXTRA = ["changes-highlighted", "snippets"]


def ensure(path):
    if os.path.isdir(path):
        return False
    if not DRY:
        os.makedirs(path, exist_ok=True)
    return True


def main():
    made = existed = 0
    for p in SHARED:
        (made := made + 1) if ensure(p) else (existed := existed + 1)

    if not B.MODULES:
        print("MODULES registry is EMPTY. Populate build_lib.MODULES first (see the toolkit README),")
        print('e.g.  "1": {"slug": "module-1", "deliver": "Module-1-Building-Blocks"}')
        print(f"\nShared scaffolding ensured ({made} created, {existed} already there).")
        return

    for mod in B.MODULES:
        pp = B.paths(mod)
        targets = [pp[k] for k in PER_MODULE_KEYS] + [f"{pp['deliver']}/{e}" for e in EXTRA]
        for t in targets:
            if ensure(t):
                made += 1
                print(f"  + {t}")
            else:
                existed += 1
    verb = "would create" if DRY else "created"
    print(f"\n{verb} {made} folders; {existed} already existed. "
          f"{len(B.MODULES)} module(s): {', '.join(B.MODULES)}.")


if __name__ == "__main__":
    main()
