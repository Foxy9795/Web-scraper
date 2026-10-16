"""
Triage the stores a coverage run left at NO_PRICE: ONE plain request per store (the page the run tried first), recording what the page
really serves, so the failures can be sorted into causes instead of guessed at.

  python scripts/triage_no_price.py --run ../docs/coverage/registry850_run1.jsonl --out ../docs/coverage/triage_no_price.jsonl

Gentle by design (concurrency 2, a pause between requests, 20 s timeout, resumable) and it never evades anything: a challenge page is
recorded as a challenge. Per store it records HTTP status, size, whether the page is a challenge (cascade.is_challenge_page), what
structured product data it carries (JSON-LD Product / offer price, OpenGraph/meta price, embedded state markers) and a guessed cause.
"""
import argparse
import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from curl_cffi.requests import AsyncSession  # noqa: E402

from app.scraper.browser_identity import CHROME_TARGET  # noqa: E402

from app.scraper.cascade import is_challenge_page  # noqa: E402

JSONLD_RE = re.compile(r'<script[^>]+ld\+json[^>]*>(.*?)</script>', re.I | re.S)
PRICE_META_RE = re.compile(r'(?:product:price:amount|og:price:amount|itemprop=["\']price["\'])', re.I)
SHELL_HINTS = ("__NEXT_DATA__", "window.__INITIAL_STATE__", "window.__PRELOADED_STATE__", "__NUXT__", 'id="root"></div>', 'id="app"></div>', "ng-version")
CAUSE_ORDER = (
    ("unreachable", lambda r: r["status"] in (None, 0)),
    ("rate_limited", lambda r: r["status"] == 429),
    ("http_error", lambda r: r["status"] is not None and r["status"] >= 400 and r["status"] != 429),
    ("challenge_page", lambda r: r["challenge"]),
    ("page_gone_or_not_product", lambda r: r["status"] in (301, 302, 404, 410)),
    ("has_structured_price_but_gate_rejected", lambda r: r["jsonld_product"] and r["jsonld_offer_price"]),
    ("jsonld_product_without_price", lambda r: r["jsonld_product"]),
    ("meta_price_only", lambda r: r["meta_price"]),
    ("js_shell", lambda r: r["shell_hint"] and r["size"] < 400_000),
    ("no_product_data_in_html", lambda r: True),
)


def inspect_html(html: str) -> dict:
    jp = offer = False
    for m in JSONLD_RE.finditer(html or ""):
        blob = m.group(1)
        if re.search(r'"@type"\s*:\s*\[?\s*"(?:Product|ProductGroup|IndividualProduct)"', blob):
            jp = True
            if re.search(r'"(?:price|lowPrice)"\s*:\s*"?\d', blob):
                offer = True
    return {
        "jsonld_product": jp,
        "jsonld_offer_price": offer,
        "meta_price": bool(PRICE_META_RE.search(html or "")),
        "shell_hint": any(h in (html or "") for h in SHELL_HINTS),
    }


def pick_cause(rec: dict) -> str:
    for name, test in CAUSE_ORDER:
        if test(rec):
            return name
    return "unknown"


async def probe(session, store: dict) -> dict:
    page = (store.get("pages") or [{}])[0]
    url = page.get("url")
    rec = {"domain": store["domain"], "url": url, "outcome": store.get("outcome"), "status": None, "size": 0, "final_url": None, "challenge": False}
    try:
        resp = await session.get(url, timeout=20, allow_redirects=True, headers={"Accept-Language": "en-US,en;q=0.9"})
        html = resp.text or ""
        rec.update(status=resp.status_code, size=len(html), final_url=str(resp.url))
        rec["challenge"] = bool(is_challenge_page(html, resp.status_code, dict(resp.headers)))
        rec.update(inspect_html(html))
    except Exception as exc:
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:80]}"
        rec.update(jsonld_product=False, jsonld_offer_price=False, meta_price=False, shell_hint=False)
    rec["cause"] = pick_cause(rec)
    return rec


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--outcomes", default="NO_PRICE")
    ap.add_argument("--domains", default="", help="comma-separated: only these stores")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--pause", type=float, default=1.5)
    args = ap.parse_args()
    wanted = set(args.outcomes.split(","))
    stores = [json.loads(line) for line in open(args.run, encoding="utf-8") if line.strip()]
    only = {d.strip() for d in args.domains.split(",") if d.strip()}
    stores = [s for s in stores if s.get("outcome") in wanted and (s.get("pages") or [{}])[0].get("url") and (not only or s["domain"] in only)]
    done = set()
    if os.path.exists(args.out):
        done = {json.loads(line)["domain"] for line in open(args.out, encoding="utf-8") if line.strip()}
    todo = [s for s in stores if s["domain"] not in done]
    print(f"{len(todo)} stores to triage ({len(done)} already done)", flush=True)
    sem = asyncio.Semaphore(args.concurrency)
    lock = asyncio.Lock()

    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        async def run(store):
            async with sem:
                rec = await probe(session, store)
                async with lock:
                    with open(args.out, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec) + "\n")
                await asyncio.sleep(args.pause)
        await asyncio.gather(*(run(s) for s in todo))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
