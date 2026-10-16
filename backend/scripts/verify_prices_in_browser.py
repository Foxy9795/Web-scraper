"""
Independent price check: open each scraped page in a real Chromium (Playwright) and look for the scraped price in what the page DISPLAYS.

  python scripts/verify_prices_in_browser.py --list verify_list.json --out browser_check.jsonl

`--list` is a JSON array of {"domain", "url", "price", "currency"}. For each page the script records:
  CONFIRMED          the page text shows the scraped price (as 1,299.99 / 1299.99 / 1,299 / 1299, Indian or Western grouping)
  NOT_SHOWN          the page loaded but the price is not in its text (the scraped price may be wrong, or rendered as an image / in another currency)
  CHALLENGE          the browser was served a bot-check page: nothing is concluded and nothing is worked around
  LOAD_FAILED        the page did not load
Gentle: 2 pages at a time, a pause between pages, no evasion. It reads; it never fills forms or clicks.
"""
import argparse
import asyncio
import json
import re
import sys

from playwright.async_api import async_playwright

CHALLENGE_TITLES = ("just a moment", "access denied", "attention required", "robot", "captcha", "pardon our interruption", "verify you are", "security check")


def spellings(price: float):
    i = int(price)
    frac = f"{price - i:.2f}"[1:]
    western, indian = f"{i:,}", f"{i:,}"
    if i >= 1000:   # Indian grouping 12,34,567
        s = str(i)
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        indian = ",".join(parts + [tail])
    out = [western + frac, indian + frac, western, indian, str(i) + frac, str(i)]
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq


def find_price(text: str, price: float):
    for s in spellings(price):
        m = re.search(r"(?<![\d.,])" + re.escape(s) + r"(?![\d]|[.,]\d)", text)
        if m:
            return s, re.sub(r"\s+", " ", text[max(0, m.start() - 30): m.end() + 20])
    return None, None


async def check(browser, item, sem):
    async with sem:
        rec = {"domain": item["domain"], "url": item["url"], "price": item["price"], "currency": item.get("currency")}
        ctx = await browser.new_context(viewport={"width": 1366, "height": 900}, locale="en-US")
        page = await ctx.new_page()
        try:
            await page.goto(item["url"], wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(5000)
            title = (await page.title() or "").strip()
            text = await page.evaluate("document.body ? document.body.innerText : ''")
            rec["title"] = title[:80]
            rec["text_len"] = len(text)
            if any(t in title.lower() for t in CHALLENGE_TITLES) or (len(text) < 400 and re.search(r"verify|captcha|robot|denied", text, re.I)):
                rec["result"] = "CHALLENGE"
            else:
                hit, ctxt = find_price(text, float(item["price"]))
                rec["result"], rec["shown_as"], rec["context"] = ("CONFIRMED", hit, ctxt) if hit else ("NOT_SHOWN", None, None)
        except Exception as exc:
            rec["result"], rec["error"] = "LOAD_FAILED", f"{type(exc).__name__}: {str(exc)[:80]}"
        finally:
            await ctx.close()
        await asyncio.sleep(1.5)
        return rec


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    items = json.load(open(args.list, encoding="utf-8"))
    sem = asyncio.Semaphore(2)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        results = await asyncio.gather(*(check(browser, it, sem) for it in items))
        await browser.close()
    with open(args.out, "w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r) + "\n")
    tally = {}
    for r in results:
        tally[r["result"]] = tally.get(r["result"], 0) + 1
    print(tally)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
