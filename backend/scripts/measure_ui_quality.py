"""UI quality of the local dashboard at a phone width (390 px) and a desktop width (1440 px), in a HEADLESS browser against the local app only.

    python scripts/measure_ui_quality.py --axe path/to/axe.min.js --out ../docs/coverage/ui_quality_<date>.json

Per page and width it reports: sideways scroll (document wider than the window), layout shift (CLS, the bar is 0.1), largest contentful paint (bar 2.5 s), and, when an axe-core file is
given, the number of critical / serious / moderate accessibility violations with their rule ids. Exit code 0 when no page has sideways scroll, CLS > 0.1, LCP > 2.5 s or a critical /
serious accessibility violation.
"""
import argparse
import json
import sys
from pathlib import Path

OBSERVER = """
window.__cls = 0; window.__lcp = 0;
new PerformanceObserver(l => { for (const e of l.getEntries()) { if (!e.hadRecentInput) window.__cls += e.value; } }).observe({type: 'layout-shift', buffered: true});
new PerformanceObserver(l => { for (const e of l.getEntries()) { window.__lcp = e.startTime; } }).observe({type: 'largest-contentful-paint', buffered: true});
"""

WIDTHS = {"phone 390": {"width": 390, "height": 844}, "desktop 1440": {"width": 1440, "height": 900}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3010")
    ap.add_argument("--axe", default="")
    ap.add_argument("--paths", nargs="*", default=["/", "/new-arrivals", "/search", "/compare", "/settings"])
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not a.base.startswith(("http://localhost", "http://127.0.0.1")):
        print("local app only")
        return 2
    axe_source = Path(a.axe).read_text(encoding="utf-8") if a.axe else ""
    from playwright.sync_api import sync_playwright

    report = {"base": a.base, "pages": {}}
    ok = True
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)
        for label, size in WIDTHS.items():
            ctx = browser.new_context(viewport=size, device_scale_factor=1)
            page = ctx.new_page()
            page.add_init_script(OBSERVER)
            paths = list(a.paths)
            for path in paths:
                row = {}
                try:
                    page.goto(a.base + path, wait_until="load", timeout=60000)
                    page.wait_for_timeout(3500)
                    row["sideways_scroll_px"] = page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
                    row["cls"] = round(page.evaluate("() => window.__cls"), 4)
                    row["lcp_ms"] = round(page.evaluate("() => window.__lcp"))
                    if axe_source:
                        page.add_script_tag(content=axe_source)
                        res = page.evaluate("async () => { const r = await axe.run(document, {resultTypes: ['violations']}); return r.violations.map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.length, where: v.nodes.slice(0, 3).map(n => ({target: n.target.join(' '), html: n.html.slice(0, 150)}))})); }")
                        row["accessibility"] = {"critical": [v for v in res if v["impact"] == "critical"], "serious": [v for v in res if v["impact"] == "serious"],
                                                "moderate_or_minor": [v["id"] for v in res if v["impact"] in ("moderate", "minor")]}
                    bad = row["sideways_scroll_px"] > 1 or row["cls"] > 0.1 or row["lcp_ms"] > 2500 or (axe_source and (row["accessibility"]["critical"] or row["accessibility"]["serious"]))
                    row["pass"] = not bad
                    ok = ok and not bad
                except Exception as exc:      # a page that does not load is a failure, not a crash of the report
                    row = {"error": str(exc)[:200], "pass": False}
                    ok = False
                report["pages"][f"{label} {path}"] = row
            ctx.close()
        browser.close()
    report["ok"] = ok
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
