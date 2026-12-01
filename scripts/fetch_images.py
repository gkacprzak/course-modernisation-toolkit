#!/usr/bin/env python3
"""Download + optimise a module's images (local backups), with backoff for Wikimedia
rate-limiting (429). Optional: pages hotlink the verified URLs, so these local copies are
backups / for self-hosting. Idempotent: skips files already present and valid.

Usage:  python3 fetch_images.py <module>      e.g. python3 fetch_images.py 6

Reads _work/module-N/images/<key>.json (hero + images with direct_url + filename) written by the
image-sourcing workflow, and writes optimised 1400px q85 JPEGs to Module-N-.../new-images/.
"""
import os, subprocess, time, sys
sys.path.insert(0, os.path.dirname(__file__))
import build_lib as B

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
MOD = sys.argv[1]; P = B.paths(MOD)
outdir = P["images"]; os.makedirs(outdir, exist_ok=True)

def finaljpg(fn):
    return os.path.join(outdir, fn if fn.lower().endswith(".jpg") else os.path.splitext(fn)[0] + ".jpg")

tasks = []
for f in sorted(os.listdir(P["imgmeta"])):
    if not f.endswith(".json"):
        continue
    r = B.load_json(f"{P['imgmeta']}/{f}")
    tasks.append((f[:-5], "hero", r["hero"]["filename"], r["hero"]["direct_url"]))
    for im in r["images"]:
        tasks.append((f[:-5], f"img{im['index']}", im["filename"], im["direct_url"]))

valid = lambda p: os.path.exists(p) and os.path.getsize(p) > 5000
todo = [t for t in tasks if not valid(finaljpg(t[2]))]
print(f"[dl] {len(tasks)} total, {len(todo)} missing", flush=True)

def fetch(url, raw):
    for attempt in range(6):
        cp = subprocess.run(["curl", "-sS", "-A", UA, "-L", "-o", raw, "-w", "%{http_code} %{size_download}", url],
                            capture_output=True, text=True)
        parts = cp.stdout.strip().split()
        code = parts[0] if parts else "ERR"
        size = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        if code == "200" and size > 5000:
            return True
        wait = 8 * (attempt + 1)
        print(f"[dl]   retry {attempt+1} (code={code} size={size}) wait {wait}s  {os.path.basename(raw)}", flush=True)
        time.sleep(wait)
    return False

done, fail = 0, []
for k, tag, fn, url in todo:
    raw = os.path.join(outdir, "_dl_" + fn)
    if fetch(url, raw):
        out = finaljpg(fn)
        subprocess.run(["sips", "-Z", "1400", "-s", "format", "jpeg", "-s", "formatOptions", "85", raw, "--out", out],
                       capture_output=True, text=True)
        os.path.exists(raw) and os.remove(raw)
        done += 1
        print(f"[dl] ok  {k}/{tag}  {os.path.getsize(out)//1024}KB  {fn}", flush=True)
    else:
        os.path.exists(raw) and os.remove(raw)
        fail.append((k, fn, url))
        print(f"[dl] FAIL {k}/{tag}  {fn}", flush=True)
    time.sleep(5)

print(f"\n[dl] COMPLETE: {done} downloaded, {len(fail)} failed", flush=True)
for f in fail:
    print("[dl]   still-missing:", *f, flush=True)
