import urllib.request, urllib.parse, json, sys, html, re

def search(term, n=4, width=1200):
    base = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action":"query","format":"json","generator":"search",
        "gsrsearch": term, "gsrnamespace":"6", "gsrlimit": str(n),
        "prop":"imageinfo","iiprop":"url|extmetadata|size|mime","iiurlwidth":str(width),
    }
    url = base + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent":"course-image-sourcing/1.0 (educational)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    pages = (data.get("query") or {}).get("pages") or {}
    out=[]
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        def g(k): 
            v=(em.get(k) or {}).get("value","")
            return re.sub(r"<[^>]+>","",html.unescape(str(v))).strip()
        out.append({
            "title": p.get("title"),
            "mime": ii.get("mime"),
            "w": ii.get("width"), "h": ii.get("height"),
            "thumb": ii.get("thumburl"),
            "full": ii.get("url"),
            "license": g("LicenseShortName"),
            "credit": g("Credit") or g("Artist"),
        })
    return out

terms = sys.argv[1:] or [
    "Occator Crater Ceres bright spots Dawn",
    "Vesta Dawn spacecraft full view",
    "Bennu OSIRIS-REx mosaic",
    "Dimorphos DART spacecraft",
    "Dinkinesh Lucy Selam satellite",
]
for t in terms:
    print("\n### QUERY:", t)
    try:
        for r in search(t):
            if r["mime"] not in ("image/jpeg","image/png"): 
                continue
            print(f"  - {r['title']}  [{r['w']}x{r['h']} {r['mime']}]  lic={r['license']}")
            print(f"      credit: {r['credit'][:110]}")
            print(f"      full : {r['full']}")
    except Exception as e:
        print("  ERROR:", e)
