"""python scripts/walled_grab.py OUTDIR tool URL... : fetch each URL with one existing browser_tools adapter and save the HTML (inspection helper, no solving)."""
import asyncio, os, re, sys, hashlib
sys.path.insert(0, ".")
from app.scraper import browser_tools
from app.scraper.cascade_helpers import is_challenge_page
async def main(out, tool, urls):
    os.makedirs(out, exist_ok=True)
    for u in urls:
        try:
            r = await browser_tools.fetch(tool, u, None, is_challenge_page, timeout=110)
        except Exception as e:
            print(u, "ERR", repr(e)[:150], flush=True); continue
        h = r.html or ""
        fn = os.path.join(out, re.sub(r"\W+", "_", u)[-80:] + ".html")
        open(fn, "w", encoding="utf8").write(h)
        print(u[-70:], r.status, len(h), "challenge" if is_challenge_page(h) else "page", "->", r.final_url[-60:], flush=True)
asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
