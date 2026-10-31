"""Does the page bounce when you move between pages? Headless browser, local app only.

Opens the catalog, scrolls a little, clicks the first product card, then goes back to the catalog, sampling window.scrollY and the document height every 50 ms during each step.
It reports how many times the scroll position CHANGED DIRECTION (a bounce: up then down then up), the largest jump, how often the document height changed, and the sampled path.

    python scripts/measure_navigation.py --out ../docs/coverage/navigation_2026-10-30.json
"""
import argparse
import json
import sys
from pathlib import Path

SAMPLER = """
window.__nav = {samples: [], on: false};
setInterval(() => { if (window.__nav.on) window.__nav.samples.push([Math.round(performance.now()), Math.round(window.scrollY), document.documentElement.scrollHeight]); }, 50);
"""


def analyse(samples):
    ys = [s[1] for s in samples]
    hs = [s[2] for s in samples]
    flips, last_dir = 0, 0
    for a, b in zip(ys, ys[1:]):
        d = (b > a) - (b < a)
        if d and last_dir and d != last_dir and abs(b - a) >= 8:
            flips += 1
        if d:
            last_dir = d
    jumps = [abs(b - a) for a, b in zip(ys, ys[1:])]
    return {"samples": len(samples), "direction_changes": flips, "largest_jump_px": max(jumps) if jumps else 0, "height_changes": sum(1 for a, b in zip(hs, hs[1:]) if a != b),
            "scroll_path": ys[:80], "height_path": hs[:80]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3010")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not a.base.startswith(("http://localhost", "http://127.0.0.1")):
        print("local app only")
        return 2
    from playwright.sync_api import sync_playwright
    report = {}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        page.add_init_script(SAMPLER)
        page.goto(a.base + "/", wait_until="load", timeout=60000)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(600)
        link = page.locator('a[href^="/products/"]').first
        if link.count() == 0:
            print("no product card found")
            return 1
        page.evaluate("() => { window.__nav.samples = []; window.__nav.on = true; }")
        link.click()
        page.wait_for_timeout(3500)
        report["catalog_to_product"] = analyse(page.evaluate("() => window.__nav.samples"))
        report["product_url"] = page.url
        page.evaluate("() => { window.__nav.samples = []; window.__nav.on = true; }")
        page.go_back()
        page.wait_for_timeout(3500)
        report["product_back_to_catalog"] = analyse(page.evaluate("() => window.__nav.samples"))
        browser.close()
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
