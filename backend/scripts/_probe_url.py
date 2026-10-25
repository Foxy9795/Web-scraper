"""probe: python scripts/_probe_url.py URL [URL...]  -> scrape_one result per URL (dev helper, noprice triage)"""
import asyncio, sys, json, logging
logging.basicConfig(level=logging.INFO)
sys.path.insert(0, ".")
sys.path.insert(0, "scripts")
import measure_store_coverage as m
async def main(urls):
    from pathlib import Path; import os; d=Path(os.environ.get("TEMP",".")) / "failhtml"; d.mkdir(exist_ok=True); m.HTML_DIR=d
    c = m.ScraperCascade()
    async def one(u):
        r = await m.scrape_one(c, {"url": u})
        print(json.dumps(r)[:600], flush=True)
    await asyncio.gather(*[one(u) for u in urls])
asyncio.run(main(sys.argv[1:]))
