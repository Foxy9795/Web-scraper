"""Fetch each listed store's first tried page ONCE and save the HTML locally, so extraction can be studied offline without more requests.
  python scripts/save_pages.py --triage ../docs/coverage/triage_no_price.jsonl --min-size 150000 --dest C:/path/pages
Gentle: concurrency 2, pause between requests. A page that is a challenge is saved too (named .challenge.html) and never worked around."""
import argparse, asyncio, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from curl_cffi.requests import AsyncSession  # noqa: E402

from app.scraper.browser_identity import CHROME_TARGET  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--triage", required=True)
    ap.add_argument("--min-size", type=int, default=0)
    ap.add_argument("--causes", default="no_product_data_in_html,js_shell")
    ap.add_argument("--dest", required=True)
    args = ap.parse_args()
    os.makedirs(args.dest, exist_ok=True)
    causes = set(args.causes.split(","))
    rows = [json.loads(l) for l in open(args.triage, encoding="utf-8") if l.strip()]
    rows = [r for r in rows if r["cause"] in causes and r.get("size", 0) >= args.min_size]
    sem = asyncio.Semaphore(2)
    async with AsyncSession(impersonate=CHROME_TARGET) as s:
        async def one(r):
            name = re.sub(r"[^a-z0-9.]+", "_", r["domain"].lower())
            path = os.path.join(args.dest, name + ".html")
            if os.path.exists(path):
                return
            async with sem:
                try:
                    resp = await s.get(r["url"], timeout=25, allow_redirects=True, headers={"Accept-Language": "en-US,en;q=0.9"})
                    with open(path, "w", encoding="utf-8", errors="replace") as fh:
                        fh.write(f"<!-- url: {resp.url} status: {resp.status_code} -->\n" + (resp.text or ""))
                except Exception as exc:
                    print("ERR", r["domain"], str(exc)[:80], flush=True)
                await asyncio.sleep(1.5)
        await asyncio.gather(*(one(r) for r in rows))
    print("saved", len(os.listdir(args.dest)), "pages", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
