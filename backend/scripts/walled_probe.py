"""walled-store survey: python scripts/walled_probe.py out.json dom1 dom2 ...
Polite (serial per domain, 1s gap) curl_cffi chrome-impersonation fetch of robots.txt, home page and
first sitemap; reports status / vendor marker / sample product URLs. Read-only; no solver logic."""
import json, re, sys, time
from curl_cffi import requests as cr

VENDORS = {"datadome": "datadome", "px-captcha": "perimeterx", "_px": "perimeterx", "akamai": "akamai",
           "cf-chl": "cloudflare", "just a moment": "cloudflare", "incapsula": "imperva", "kasada": "kasada",
           "captcha": "captcha", "access denied": "denied", "pardon our interruption": "imperva"}

def vendor(t):
    t = t.lower()
    return [v for k, v in VENDORS.items() if k in t][:3]

def get(s, url, **kw):
    try:
        r = s.get(url, timeout=25, allow_redirects=True, **kw)
        return r.status_code, r.text, str(r.url)
    except Exception as e:
        return 0, repr(e)[:120], url

def main(out, doms):
    res = {}
    for d in doms:
        host = d.split("/")[0]; path = d[len(host):]
        base = "https://www." + host
        s = cr.Session(impersonate="chrome")
        row = {}
        st, t, u = get(s, base + "/robots.txt")
        row["robots"] = st
        sm = re.findall(r"(?im)^sitemap:\s*(\S+)", t) if st == 200 else []
        st, t, u = get(s, base + (path or "/"))
        row["home"] = [st, len(t), vendor(t) if st != 200 or len(t) < 20000 else []]
        row["sitemaps"] = sm[:4]
        prod = []
        for smu in sm[:3]:
            time.sleep(1)
            st2, t2, _ = get(s, smu)
            locs = re.findall(r"<loc>\s*([^<\s]+)", t2) if st2 == 200 else []
            row.setdefault("sm_status", []).append(st2)
            prod += locs[:6]
        row["sample_locs"] = prod[:8]
        res[d] = row
        print(d, row["robots"], row["home"], row.get("sm_status"), len(prod), flush=True)
        time.sleep(1)
    json.dump(res, open(out, "w"), indent=1)

main(sys.argv[1], sys.argv[2:])
