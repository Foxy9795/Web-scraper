"""find PDP candidates from sitemaps (descends one/two index levels). python scripts/walled_pdps.py probe.json out.json"""
import json, re, sys, time, gzip
from curl_cffi import requests as cr
probe = json.load(open(sys.argv[1])); out = {}
s = cr.Session(impersonate="chrome")
def locs(u):
    try:
        r = s.get(u, timeout=30)
        if r.status_code != 200: return []
        b = r.content
        if b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
        return re.findall(r"<loc>\s*([^<\s]+)", b.decode("utf8", "ignore"))
    except Exception: return []
BAD = re.compile(r"/(blog|help|about|stores?|category|categories|c|cat|brands?|pages?)/|\.(jpg|png|xml)$", re.I)
for d, row in probe.items():
    if not row.get("sample_locs"): continue
    found = []
    queue = [l for l in row["sample_locs"] if l.endswith((".xml", ".xml.gz")) or "sitemap" in l][:3]
    direct = [l for l in row["sample_locs"] if l not in queue]
    found += direct
    for q in queue:
        time.sleep(1)
        ls = locs(q)
        sub = [l for l in ls if "sitemap" in l or l.endswith((".xml", ".xml.gz"))]
        if sub and len(sub) == len(ls):
            pick = [x for x in sub if re.search("product|item|pdp|sku|prod", x, re.I)] or sub
            time.sleep(1); ls = locs(pick[0])
        found += ls[:400:40]
    out[d] = [u for u in found if not BAD.search(u)][:8]
    print(d, len(out[d]), out[d][:2], flush=True)
json.dump(out, open(sys.argv[2], "w"), indent=1)
