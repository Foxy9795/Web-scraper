"""python scripts/walled_pdp_check.py URL... : plain impersonated GET, report status/size/JSON-LD offers/price meta (read-only helper)"""
import re, sys, json
from curl_cffi import requests as cr
s = cr.Session(impersonate="chrome")
for u in sys.argv[1:]:
    try:
        r = s.get(u, timeout=30); t = r.text
    except Exception as e:
        print(u, "ERR", repr(e)[:100]); continue
    ld = re.findall(r'application/ld\+json[^>]*>(.*?)</script>', t, re.S)
    prices = re.findall(r'"(?:price|lowPrice|salePrice)"\s*:\s*"?([\d.,]+)', t)[:4]
    og = re.findall(r'(?:product:price:amount|og:price:amount)"[^>]*content="([^"]+)', t)
    print(u[-70:], r.status_code, len(t), "ld:", len(ld), "Product" in " ".join(ld), prices, og, flush=True)
