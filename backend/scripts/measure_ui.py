"""How the dashboard feels, measured in a HEADLESS browser against the local app only (never a store): for each page it records load timings, largest contentful paint,
layout shift, and main-thread blocking (long tasks over 50 ms: count, total blocking time, worst) during load and during scrolling, plus how many bytes of script and
images the page pulled.

    python scripts/measure_ui.py --base http://localhost:3010 --out ../docs/coverage/ui_2026-10-30.json

The crawl and other programs share this machine while it runs, so the numbers are worst-case ones. Needs Playwright with Chromium or Edge (headless only).
"""
import argparse
import json
import sys
import time
from pathlib import Path

OBSERVER = """
window.__m = {lcp: 0, cls: 0, longTasks: []};
new PerformanceObserver(l => { for (const e of l.getEntries()) window.__m.lcp = e.startTime; }).observe({type: 'largest-contentful-paint', buffered: true});
new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__m.cls += e.value; }).observe({type: 'layout-shift', buffered: true});
new PerformanceObserver(l => { for (const e of l.getEntries()) window.__m.longTasks.push([Math.round(e.startTime), Math.round(e.duration)]); }).observe({type: 'longtask', buffered: true});
"""


def summarize(m, start_after=0):
    tasks = [d for t, d in m["longTasks"] if t >= start_after]
    return {"long_tasks": len(tasks), "total_blocking_ms": int(sum(max(0, d - 50) for d in tasks)), "worst_task_ms": max(tasks) if tasks else 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3010")
    ap.add_argument("--out", default="")
    ap.add_argument("--paths", nargs="*", default=["/", "/products/1", "/new-arrivals", "/search", "/compare", "/settings"])
    a = ap.parse_args()
    if not a.base.startswith(("http://localhost", "http://127.0.0.1")):
        print("local app only")
        return 2
    from playwright.sync_api import sync_playwright
    report = {"base": a.base, "pages": {}}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
            report["browser"] = "msedge headless"
        except Exception:
            browser = p.chromium.launch(headless=True)
            report["browser"] = "chromium headless"
        for path in a.paths:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            sizes = {"script": 0, "image": 0, "other": 0, "requests": 0}

            def on_response(r, sizes=sizes):
                try:
                    kind = r.request.resource_type
                    body = int(r.headers.get("content-length") or 0)
                    sizes["script" if kind == "script" else "image" if kind == "image" else "other"] += body
                    sizes["requests"] += 1
                except Exception:
                    pass

            page.on("response", on_response)
            page.add_init_script(OBSERVER)
            t0 = time.time()
            try:
                page.goto(a.base + path, wait_until="load", timeout=60000)
                page.wait_for_timeout(2500)
                load = page.evaluate("() => { const n = performance.getEntriesByType('navigation')[0]; return {dcl: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd)} }")
                m_load = page.evaluate("() => JSON.parse(JSON.stringify(window.__m))")
                cut = max([t + d for t, d in m_load["longTasks"]] or [0])
                for _ in range(6):
                    page.mouse.wheel(0, 700)
                    page.wait_for_timeout(250)
                page.wait_for_timeout(600)
                m_all = page.evaluate("() => JSON.parse(JSON.stringify(window.__m))")
                report["pages"][path] = {"dom_content_loaded_ms": load["dcl"], "load_ms": load["load"], "lcp_ms": round(m_all["lcp"]), "cls": round(m_all["cls"], 3),
                                         "during_load": summarize(m_load), "during_scroll": summarize(m_all, cut), "script_kb": sizes["script"] // 1024, "image_kb": sizes["image"] // 1024,
                                         "requests": sizes["requests"], "wall_s": round(time.time() - t0, 1), "title": page.title()[:60]}
            except Exception as exc:
                report["pages"][path] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
            ctx.close()
        browser.close()
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
