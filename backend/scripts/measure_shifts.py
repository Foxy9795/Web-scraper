"""Lists every layout shift (content jumping while a page loads) on local dashboard pages, with the elements that moved, in a HEADLESS browser against the local app only.

    python scripts/measure_shifts.py --paths / /products/4 --out ../docs/coverage/shifts_2026-10-30.json

A layout shift is content that moves after it was first painted (an image without reserved height, a block that appears above others, a font swap). Transform animations are not
layout shifts and are not listed. `cls` is the sum (Google's "good" is under 0.1); each row gives when (ms), how much, and the moved elements.
"""
import argparse
import json
import sys
from pathlib import Path

OBSERVER = """
window.__shifts = [];
new PerformanceObserver(l => { for (const e of l.getEntries()) { if (e.hadRecentInput) continue;
  window.__shifts.push({t: Math.round(e.startTime), v: +e.value.toFixed(4), n: (e.sources || []).slice(0, 4).map(s => { const el = s.node; if (!el) return '?';
    const cls = (typeof el.className === 'string' ? el.className : '').trim().split(/\\s+/).slice(0, 3).join('.');
    return (el.tagName || '?').toLowerCase() + (el.id ? '#' + el.id : '') + (cls ? '.' + cls : '') + ' ' + Math.round(s.previousRect.y) + '->' + Math.round(s.currentRect.y) + ' h' + Math.round(s.previousRect.height) + '->' + Math.round(s.currentRect.height); })}); } })
  .observe({type: 'layout-shift', buffered: true});
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3010")
    ap.add_argument("--paths", nargs="*", default=["/", "/products/4"])
    ap.add_argument("--out", default="")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    a = ap.parse_args()
    if not a.base.startswith(("http://localhost", "http://127.0.0.1")):
        print("local app only")
        return 2
    from playwright.sync_api import sync_playwright
    report = {"base": a.base, "pages": {}}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)
        for path in a.paths:
            ctx = browser.new_context(viewport={"width": a.width, "height": a.height})
            page = ctx.new_page()
            page.add_init_script(OBSERVER)
            page.goto(a.base + path, wait_until="load", timeout=60000)
            page.wait_for_timeout(4000)
            shifts = page.evaluate("() => window.__shifts")
            report["pages"][path] = {"cls": round(sum(s["v"] for s in shifts), 4), "shift_count": len(shifts), "shifts": [s for s in shifts if s["v"] >= 0.001][:25]}
            ctx.close()
        browser.close()
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
