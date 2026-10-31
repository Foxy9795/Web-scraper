import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import re
import urllib.parse
from curl_cffi.requests import Session
from app.scraper.browser_identity import CHROME_TARGET
from app.services.store_registry import is_genuine_product_pdp_url

s = Session(impersonate=CHROME_TARGET)
for dom in ["cvs.com", "autozone.com", "ralphlauren.com", "keh.com", "fnac.com"]:
    q = f"site:{dom} buy"
    try:
        r = s.post("https://html.duckduckgo.com/html/", data={"q": q}, timeout=10)
        links = re.findall(r'href="//duckduckgo\.com/l/\?uddg=([^&"]+)', r.text)
        decoded = [urllib.parse.unquote(l) for l in links]
        valid = [u for u in decoded if dom in u and is_genuine_product_pdp_url(u)]
        print(dom, "-> found:", len(valid), valid[:2])
    except Exception as e:
        print(dom, "error:", e)
