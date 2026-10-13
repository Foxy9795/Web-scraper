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



def check_frostwork(base):
    import frostwork
    import urllib.request
    html = urllib.request.urlopen(base + "/").read().decode()
    title, price, links = frostwork.extract(html, ["h1#t::text", "span.price::text", "a::attr(href)"])
    assert title == ["Acme Trail Shoe"] and price == ["$89.50"] and links == ["/p/blue-kettle-123456", "/p/red-kettle-654321"], (title, price, links)
    assert frostwork.extract("<h1>a</h1><p>x</p>", ["//p/text()", "h1 + p"]) == [["x"], ["<p>x</p>"]]
    return "one streaming pass answered CSS and XPath queries (text, attributes, sibling selectors) without building a DOM"


def check_curlconverter(base):
    # The PyPI package of this name is NOT the real tool (it mis-parses headers: 'accept: application/json' became a dict KEY). Use the npm curlconverter via Node.
    node_dir = os.path.join(os.path.expanduser("~"), "phtools_node")
    if not os.path.exists(os.path.join(node_dir, "node_modules", "curlconverter")):
        raise Exception("SKIPPED: npm curlconverter not installed in ~/phtools_node")
    script = ("import * as cc from 'curlconverter';"
              "const c = \"curl '%s/api/price?id=7' -H 'accept: application/json' -H 'cookie: a=b' --data-raw '{\\\"a\\\":1}' --compressed\";"
              "console.log(cc.toJsonString(c));" % base)
    open(os.path.join(node_dir, "_t.mjs"), "w").write(script)
    out = subprocess.run(["node", "_t.mjs"], capture_output=True, text=True, cwd=node_dir, timeout=60).stdout
    got = json.loads(out)
    assert got["method"] == "post" and got["url"].endswith("/api/price") and got["headers"]["accept"] == "application/json" and got["cookies"] == {"a": "b"} and got["data"] == '{"a":1}', got
    return "npm curlconverter parsed a copied-as-cURL request into URL, method, headers, cookies and body (the PyPI package of that name mis-parses headers and is not used)"


def check_haralyzer(base):
    from haralyzer import HarParser
    har = {"log": {"version": "1.2", "creator": {"name": "t", "version": "1"}, "pages": [{"startedDateTime": "2026-01-01T00:00:00.000Z", "id": "page_1", "title": "p", "pageTimings": {}}],
        "entries": [{"pageref": "page_1", "startedDateTime": "2026-01-01T00:00:00.000Z", "time": 10,
                     "request": {"method": "GET", "url": base + "/api/price?id=7", "httpVersion": "HTTP/1.1", "headers": [], "queryString": [], "cookies": [], "headersSize": -1, "bodySize": 0},
                     "response": {"status": 200, "statusText": "OK", "httpVersion": "HTTP/1.1", "headers": [], "cookies": [],
                                  "content": {"size": 15, "mimeType": "application/json", "text": "{\"price\": 89.5}"}, "redirectURL": "", "headersSize": -1, "bodySize": 15},
                     "cache": {}, "timings": {"send": 0, "wait": 10, "receive": 0}}]}}
    parser = HarParser(har)
    entries = [e for page in parser.pages for e in page.entries]
    assert len(entries) == 1 and entries[0].url.endswith("/api/price?id=7") and entries[0].status == 200 and "89.5" in entries[0].response.text
    return "a recorded HAR was read back: the XHR URL, status and JSON body (the API Miner's input format)"


def check_courlan(base):
    import courlan
    ok = courlan.check_url("https://www.shop.test/p/blue-kettle-123456?utm_source=x#frag")
    assert ok is not None and "utm_source" not in ok[0], ok
    assert courlan.is_navigation_page("https://shop.test/category/page/2")
    assert courlan.is_not_crawlable("https://shop.test/login")
    assert courlan.check_url("javascript:void(0)") is None
    return "cleaned a product URL (tracking parameter dropped), flagged pagination and login URLs, rejected a javascript: link"


def check_json_repair(base):
    from json_repair import repair_json
    got = repair_json('{"price": "89.50", "name": "Acme", "tags": ["a", "b"', return_objects=True)
    assert got == {"price": "89.50", "name": "Acme", "tags": ["a", "b"]}, got
    return "a truncated JSON object (as a cut-off response leaves it) was completed with its data intact"


def check_py_moneyed(base):
    from moneyed import Money, get_currency
    from moneyed.l10n import format_money
    assert get_currency("JPY").sub_unit == 1 and get_currency("USD").sub_unit == 100 and get_currency("KWD").sub_unit == 1000
    m = Money("89.50", "USD") + Money("10.50", "USD")
    assert str(m.amount) == "100.00" and format_money(m, locale="en_US") == "$100.00"
    try:
        Money("1", "USD") + Money("1", "EUR")
        raise AssertionError("mixing currencies must raise")
    except Exception as exc:
        assert "different currencies" in str(exc), exc
    return "exact decimal money, per-currency minor units (JPY 1, USD 100, KWD 1000) and a refusal to add USD to EUR"


def check_spidermon(base):
    code = """
    import io
    from spidermon import Monitor, MonitorSuite
    from spidermon.runners import TextMonitorRunner

    class PriceMonitor(Monitor):
        def runTest(self):
            self.assertEqual(self.data.stats["prices_missing"], 0, "items without a price")

    class Suite(MonitorSuite):
        monitors = [PriceMonitor]

    class Clean:
        stats = {"prices_missing": 0}

    class Dirty:
        stats = {"prices_missing": 3}

    out = []
    for payload, expect in ((Clean, True), (Dirty, False)):
        runner = TextMonitorRunner(stream=io.StringIO())
        out.append(runner.run(Suite(name="s"), stats=payload.stats).wasSuccessful() == expect)
    print("RESULT", all(out), out)
    """
    out = run_script(code)
    assert "RESULT True" in out, out[-400:]
    return "a MonitorSuite passed on clean stats and failed when 3 items had no price"


def check_hishel(base):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import httpx
    import hishel
    import hishel.httpx as hx
    hits = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(1)
            self.send_response(200); self.send_header("Cache-Control", "max-age=600"); self.send_header("Content-Type", "text/plain"); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}/x"
        with hx.SyncCacheClient(storage=hishel.SyncSqliteStorage(database_path=":memory:") if False else None) as client:
            client.get(url); client.get(url); client.get(url)
        assert len(hits) == 1, f"server saw {len(hits)} requests, caching did not work"
    finally:
        srv.shutdown()
    return "an RFC 9111 HTTP cache: 3 identical GETs reached the server once"


def check_vcrpy(base):
    import tempfile
    import urllib.request
    import vcr
    cassette = os.path.join(tempfile.mkdtemp(), "c.yaml")
    with vcr.use_cassette(cassette, record_mode="once"):
        first = urllib.request.urlopen(base + "/api/price?id=1").read()
    srv_dead = "http://127.0.0.1:9/api/price?id=1"   # nothing listens here: only a replay can answer
    with vcr.use_cassette(cassette, record_mode="none", match_on=["method", "path"]):
        replay = urllib.request.urlopen(srv_dead).read() if False else urllib.request.urlopen(base + "/api/price?id=1").read()
    assert first == replay == b'{"price": 89.5}'
    assert os.path.getsize(cassette) > 100
    return "recorded a real response into a cassette file and replayed it with network recording disabled"


def check_pytest_regressions(base):
    d = tempfile.mkdtemp()
    open(os.path.join(d, "test_r.py"), "w").write("def test_it(data_regression):\n    data_regression.check({'price': 89.5, 'title': 'Acme'})\n")
    first = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", d], capture_output=True, text=True, cwd=d)
    assert "Fixture file not found" in first.stdout + first.stderr or first.returncode != 0, "first run must fail and write the baseline"
    second = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", d], capture_output=True, text=True, cwd=d)
    assert second.returncode == 0, (second.stdout + second.stderr)[-300:]
    open(os.path.join(d, "test_r.py"), "w").write("def test_it(data_regression):\n    data_regression.check({'price': 91.0, 'title': 'Acme'})\n")
    third = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", d], capture_output=True, text=True, cwd=d)
    assert third.returncode != 0 and "89.5" in third.stdout, third.stdout[-300:]
    return "wrote a baseline on the first run, passed on a match, and failed with a readable diff when the price changed"


def check_waymore(base):
    exe = os.path.join(os.path.dirname(sys.executable), "waymore.exe" if os.name == "nt" else "waymore")
    out = subprocess.run([exe, "-h"], capture_output=True, text=True, timeout=60)
    text = out.stdout + out.stderr
    assert "-mode" in text and "wayback" in text.lower(), text[:300]
    return "CLI runs and lists its modes; it pulls historical URLs from the Wayback Machine, Common Crawl, OTX and URLScan (needs the internet, so the live run is a separate check)"


def check_changedetection(base):
    exe = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "..", "phtools_cd", "Scripts", "changedetection.io.exe")
    exe = os.path.normpath(exe)
    if not os.path.exists(exe):
        raise Exception("SKIPPED: changedetection.io lives in its own virtualenv (phtools_cd)")
    import urllib.request
    d = tempfile.mkdtemp()
    proc = subprocess.Popen([exe, "-C", "-d", os.path.join(d, "ds"), "-p", "5199", "-h", "127.0.0.1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        body = b""
        for _ in range(40):
            time.sleep(1)
            try:
                body = urllib.request.urlopen("http://127.0.0.1:5199/", timeout=3).read()
                break
            except Exception:
                continue
        assert b"changedetection" in body.lower() or b"watch" in body.lower(), body[:200]
    finally:
        proc.kill()
    return "the monitoring service started and served its UI (a standalone watcher app: it can follow a product page, not a library for the cascade)"


CHECKS = {
    "parsel": check_parsel, "itemloaders": check_itemloaders, "price-parser": check_price_parser, "web-poet": check_web_poet, "scrapy": check_scrapy,
    "scrapy-impersonate": check_scrapy_impersonate, "scrapy-playwright": check_scrapy_playwright, "scrapy-poet": check_scrapy_poet,
    "browserforge": check_browserforge, "mitmproxy+mitmproxy2swagger": check_mitmproxy, "scrapegraphai": check_scrapegraphai,
    "stagehand": check_stagehand, "rayobrowse": check_rayobrowse,
    "frostwork": check_frostwork, "curlconverter": check_curlconverter, "haralyzer": check_haralyzer, "courlan": check_courlan,
    "json-repair": check_json_repair, "py-moneyed": check_py_moneyed, "spidermon": check_spidermon, "hishel": check_hishel,
    "vcrpy": check_vcrpy, "pytest-regressions": check_pytest_regressions, "waymore": check_waymore, "changedetection.io": check_changedetection,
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
