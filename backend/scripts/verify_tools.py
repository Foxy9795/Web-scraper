"""
Functional verification of the third-party tools in the isolated tools environment (run with that interpreter, not the app's):

    <tools-python> scripts/verify_tools.py [--only name,name] [--json out.json]

Each check starts a local test server (a page with JSON-LD, a JavaScript-rendered price and links) and uses the tool for real; a tool PASSes only when it
returns what the page actually contains. Nothing here talks to a retailer. Results feed docs/TOOLS.md.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = b"""<!doctype html><html><head><title>Acme Trail Shoe</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Acme Trail Shoe","sku":"AT-1","offers":{"@type":"Offer","price":"89.50","priceCurrency":"USD"}}</script>
</head><body><h1 id="t">Acme Trail Shoe</h1><span class="price">$89.50</span><div id="js">loading</div>
<a href="/p/blue-kettle-123456">Blue kettle</a><a href="/p/red-kettle-654321">Red kettle</a>
<script>document.getElementById('js').textContent = 'JS-PRICE-' + (40 + 9.99).toFixed(2);</script></body></html>"""
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                           "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if os.path.exists(p)), None)


class _H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/price"):
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"price": 89.5}')
            return
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(PAGE)

    def log_message(self, *a):
        pass


def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def run_script(code: str, timeout: int = 120) -> str:
    """Run a Scrapy-style script in a fresh interpreter (Twisted's reactor can only start once per process)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as fh:
        fh.write(textwrap.dedent(code))
        path = fh.name
    try:
        out = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        return (out.stdout or "") + (out.stderr or "")[-600:]
    finally:
        os.unlink(path)


# ---- checks: each returns a short detail string or raises -----------------------------------------------------------------------------------------
def check_parsel(base):
    from parsel import Selector
    s = Selector(text=PAGE.decode())
    assert s.css("h1::text").get() == "Acme Trail Shoe" and s.xpath("//span[@class='price']/text()").get() == "$89.50"
    assert len(s.css("a::attr(href)").getall()) == 2
    return "css + xpath selectors read the title, price and 2 links"


def check_itemloaders(base):
    from itemloaders import ItemLoader
    from itemloaders.processors import MapCompose, TakeFirst
    from parsel import Selector
    loader = ItemLoader(selector=Selector(text=PAGE.decode()))
    loader.default_output_processor = TakeFirst()
    loader.add_css("name", "h1::text")
    loader.add_css("price", ".price::text", MapCompose(lambda v: float(v.replace("$", ""))))
    item = loader.load_item()
    assert item == {"name": "Acme Trail Shoe", "price": 89.5}, item
    return f"loader produced {item}"


def check_price_parser(base):
    from price_parser import Price
    cases = {"$1,299.00": (1299.0, "$"), "1.299,00 €": (1299.0, "€"), "Rs. 4,999": (4999.0, "Rs"), "£24.18 (was £30)": (24.18, "£")}
    got = {}
    for text, (amount, cur) in cases.items():
        p = Price.fromstring(text)
        assert float(p.amount) == amount and p.currency == cur, (text, p)
        got[text] = float(p.amount)
    return f"4 formats parsed correctly: {got}"


def check_web_poet(base):
    from web_poet import HttpResponse, WebPage, field

    class Shoe(WebPage):
        @field
        def name(self):
            return self.css("h1::text").get()

        @field
        def price(self):
            return float(self.css(".price::text").get().replace("$", ""))

    page = Shoe(response=HttpResponse("https://shop.example/p/1", body=PAGE))
    item = asyncio_run(page.to_item())
    assert item["name"] == "Acme Trail Shoe" and item["price"] == 89.5, item
    return f"page object produced {item}"


def asyncio_run(coro):
    import asyncio
    return asyncio.run(coro)


def check_scrapy(base):
    out = run_script(f'''
        import scrapy
        from scrapy.crawler import CrawlerProcess
        class S(scrapy.Spider):
            name = "s"; start_urls = ["{base}/"]
            custom_settings = {{"LOG_LEVEL": "ERROR", "ROBOTSTXT_OBEY": False}}
            def parse(self, r):
                print("RESULT", r.css("h1::text").get(), r.css(".price::text").get(), len(r.css("a::attr(href)").getall()))
        p = CrawlerProcess(); p.crawl(S); p.start()
    ''')
    assert "RESULT Acme Trail Shoe $89.50 2" in out, out[-300:]
    return "spider crawled the page and extracted title, price and 2 links"


def check_scrapy_impersonate(base):
    out = run_script(f'''
        import scrapy
        from scrapy.crawler import CrawlerProcess
        class S(scrapy.Spider):
            name = "s"
            custom_settings = {{"LOG_LEVEL": "ERROR", "ROBOTSTXT_OBEY": False, "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
                "DOWNLOAD_HANDLERS": {{"http": "scrapy_impersonate.ImpersonateDownloadHandler", "https": "scrapy_impersonate.ImpersonateDownloadHandler"}}}}
            async def start(self):
                yield scrapy.Request("{base}/", meta={{"impersonate": "chrome"}}, callback=self.parse)
            def start_requests(self):
                yield scrapy.Request("{base}/", meta={{"impersonate": "chrome"}}, callback=self.parse)
            def parse(self, r):
                print("RESULT", r.css("h1::text").get(), r.css(".price::text").get())
        p = CrawlerProcess(); p.crawl(S); p.start()
    ''')
    assert "RESULT Acme Trail Shoe $89.50" in out, out[-300:]
    return "requests went through curl_cffi impersonation (scrapy-impersonate handler) and parsed"


def check_scrapy_playwright(base):
    if not CHROME:
        raise RuntimeError("no Chrome found")
    out = run_script(f'''
        import scrapy
        from scrapy.crawler import CrawlerProcess
        class S(scrapy.Spider):
            name = "s"
            custom_settings = {{"LOG_LEVEL": "ERROR", "ROBOTSTXT_OBEY": False, "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
                "DOWNLOAD_HANDLERS": {{"http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler", "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler"}},
                "PLAYWRIGHT_LAUNCH_OPTIONS": {{"headless": True, "executable_path": r"{CHROME}"}}}}
            def start_requests(self):
                yield scrapy.Request("{base}/", meta={{"playwright": True}}, callback=self.parse)
            async def start(self):
                yield scrapy.Request("{base}/", meta={{"playwright": True}}, callback=self.parse)
            def parse(self, r):
                print("RESULT", r.css("#js::text").get())
        p = CrawlerProcess(); p.crawl(S); p.start()
    ''', 180)
    assert "RESULT JS-PRICE-49.99" in out, out[-300:]
    return "Playwright rendered the page: the JavaScript-filled price was visible to the spider"


def check_scrapy_poet(base):
    out = run_script(f'''
        import scrapy
        from scrapy.crawler import CrawlerProcess
        from web_poet import WebPage, field
        class Shoe(WebPage):
            @field
            def name(self): return self.css("h1::text").get()
            @field
            def price(self): return float(self.css(".price::text").get().replace("$", ""))
        class S(scrapy.Spider):
            name = "s"; start_urls = ["{base}/"]
            custom_settings = {{"LOG_LEVEL": "WARNING", "ROBOTSTXT_OBEY": False, "ADDONS": {{"scrapy_poet.Addon": 300}}}}
            async def parse(self, response, page: Shoe):
                item = await page.to_item()
                print("RESULT", item["name"], item["price"])
        p = CrawlerProcess(); p.crawl(S); p.start()
    ''')
    assert "RESULT Acme Trail Shoe 89.5" in out, out[-300:]
    return "page object was injected into the spider callback and produced the item"


def check_browserforge(base):
    from browserforge.fingerprints import FingerprintGenerator
    from browserforge.headers import HeaderGenerator
    h = HeaderGenerator().generate(browser="chrome", os="windows")
    fp = FingerprintGenerator().generate(browser="chrome", os="windows")
    ua = h.get("User-Agent") or h.get("user-agent")
    assert ua and "Chrome/" in ua and fp.navigator.userAgent
    return f"generated headers + fingerprint (UA {ua[:60]}...); the repo keeps it OUT of requests because it picks a random Chrome version, contradicting the TLS target"


def check_mitmproxy(base):
    import shutil
    exe = shutil.which("mitmdump") or os.path.join(os.path.dirname(sys.executable), "mitmdump.exe" if os.name == "nt" else "mitmdump")
    assert os.path.exists(exe), "mitmdump not found"
    tmp = tempfile.mkdtemp(prefix="mitm_")
    flows = os.path.join(tmp, "flows.mitm")
    port = 18999
    proc = subprocess.Popen([exe, "-p", str(port), "-w", flows, "-q", "--set", "block_global=false"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(4)
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}"}))
        body = opener.open(base.replace("127.0.0.1", "localhost") + "/api/price", timeout=15).read()
        assert b"89.5" in body
    finally:
        proc.terminate()
        proc.wait(timeout=15)
    assert os.path.getsize(flows) > 100, "no flows were recorded"
    spec = os.path.join(tmp, "spec.yml")
    m2s = os.path.join(os.path.dirname(sys.executable), "mitmproxy2swagger.exe" if os.name == "nt" else "mitmproxy2swagger")
    r = subprocess.run([m2s, "-i", flows, "-o", spec, "-p", base.replace("127.0.0.1", "localhost"), "-f", "flow", "--examples"], capture_output=True, text=True, timeout=60)
    assert os.path.exists(spec) and "/api/price" in open(spec, encoding="utf-8").read(), (r.stdout + r.stderr)[-300:]
    return "mitmdump recorded a proxied request; mitmproxy2swagger turned the flow into an OpenAPI spec listing /api/price"


def check_scrapegraphai(base):
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("SKIPPED: no GEMINI_API_KEY in the environment")
    from scrapegraphai.graphs import SmartScraperGraph
    config = {"llm": {"api_key": key, "model": os.environ.get("PRICEHOUND_VERIFY_MODEL", "google_genai/gemini-3.1-flash-lite"), "temperature": 0}, "verbose": False, "headless": True}
    g = SmartScraperGraph(prompt="What is the product name and its price? Reply as JSON.", source=base + "/", config=config)
    result = g.run()
    text = json.dumps(result)
    assert "89.5" in text and "Acme" in text, text[:300]
    return f"Gemini-backed graph extracted: {text[:140]}"


def check_stagehand(base):
    import stagehand
    names = [n for n in dir(stagehand) if not n.startswith("_")]
    needs = [n for n in names if "browserbase" in n.lower() or "Stagehand" in n]
    raise RuntimeError(f"INFO: SDK imports ({needs[:6]}); it drives a Browserbase/Stagehand server with an LLM, so it is an agent platform, not a fetcher")


def check_rayobrowse(base):
    import rayobrowse
    names = [n for n in dir(rayobrowse) if not n.startswith("_")]
    raise RuntimeError(f"INFO: SDK imports ({names[:5]}); it requests browsers from Rayobyte's cloud gateway (account/API key required), so it is not a free local tool")


CHECKS = {
    "parsel": check_parsel, "itemloaders": check_itemloaders, "price-parser": check_price_parser, "web-poet": check_web_poet, "scrapy": check_scrapy,
    "scrapy-impersonate": check_scrapy_impersonate, "scrapy-playwright": check_scrapy_playwright, "scrapy-poet": check_scrapy_poet,
    "browserforge": check_browserforge, "mitmproxy+mitmproxy2swagger": check_mitmproxy, "scrapegraphai": check_scrapegraphai,
    "stagehand": check_stagehand, "rayobrowse": check_rayobrowse,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    wanted = [n.strip() for n in args.only.split(",") if n.strip()] or list(CHECKS)
    srv, base = server()
    results = []
    for name in wanted:
        t0 = time.time()
        try:
            detail = CHECKS[name](base)
            status = "PASS"
        except Exception as exc:
            msg = str(exc)
            status = "SKIP" if msg.startswith("SKIPPED") else "INFO" if msg.startswith("INFO") else "FAIL"
            detail = msg[:300] if status != "FAIL" else (type(exc).__name__ + ": " + msg)[:300]
            if status == "FAIL":
                detail += " | " + traceback.format_exc().strip().splitlines()[-3].strip()[:120]
        results.append({"tool": name, "status": status, "seconds": round(time.time() - t0, 1), "detail": detail})
        print(f"{status:<5} {name:<30} {results[-1]['seconds']:>5}s  {detail[:170]}", flush=True)
    srv.shutdown()
    if args.json:
        json.dump(results, open(args.json, "w", encoding="utf-8"), indent=1)
    return 0 if all(r["status"] in ("PASS", "SKIP", "INFO") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
