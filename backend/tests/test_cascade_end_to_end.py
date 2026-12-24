"""
ScraperCascade.scrape() end to end against a real local web server: no mocked fetchers, no recorded fixtures for the fetch itself.

It answers "does the pipeline really turn a product page into a price?" for the page shapes retailers use, including the escalation from a
plain fetch to a real browser when the price only exists after JavaScript runs, and "does it refuse to invent a price?" for pages that are not
products or that are bot challenges. Only the SSRF guard is swapped (loopback is its whole job to block) so it admits the test server alone.
"""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import browser_setup
from app.scraper import cascade as cascade_module
from app.scraper.cascade import ScraperCascade

JSONLD_PAGE = b"""<!doctype html><html><head><title>Acme Trail Shoe</title>
<meta property="og:type" content="product">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Acme Trail Shoe","sku":"ACME-1",
"image":"https://img.example.test/acme-shoe.jpg","offers":{"@type":"Offer","price":"79.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script>
</head><body><h1>Acme Trail Shoe</h1><button>Add to cart</button></body></html>"""

JS_PAGE = b"""<!doctype html><html><head><title>Zed Widget Pro</title><meta property="og:type" content="product"></head>
<body><h1 itemprop="name">Zed Widget Pro</h1>
<div class="product-price" id="p">Loading price...</div>
<button id="add-to-cart" class="add-to-cart">Add to cart</button>
<script>setTimeout(function(){document.getElementById('p').innerHTML='<span class="price">$49.99</span>';}, 300);</script>
</body></html>"""

CHALLENGE_PAGE = b"""<!doctype html><html><head><title>Just a moment...</title></head><body>
<h1>Checking your browser before accessing the site</h1><p>Enable JavaScript and cookies to continue. cf-browser-verification</p></body></html>"""

ARTICLE_PAGE = b"""<!doctype html><html><head><title>Ten best running shoes of the year</title><meta property="og:type" content="article"></head>
<body><article><h1>Ten best running shoes of the year</h1><p>Our favourite costs just $129.99 and the runner-up is $89.00 at most stores.</p></article></body></html>"""

SHOPIFY_SHELL = b"""<!doctype html><html><head><title>Blue Mug - Corner Shop</title><meta property="og:type" content="product">
<link rel="canonical" href="/products/blue-mug"></head><body><div id="app">Loading...</div></body></html>"""

SHOPIFY_JS = (b'{"id":99,"title":"Blue Mug","handle":"blue-mug","available":true,"vendor":"Corner Shop","type":"Mugs",'
              b'"variants":[{"id":11,"title":"Default Title","price":2940,"available":true,"sku":"MUG-1"}],'
              b'"featured_image":"//cdn.example.test/blue-mug.jpg"}')

PAGES = {
    "/products/blue-mug": (200, SHOPIFY_SHELL),
    "/products/blue-mug.js": (200, SHOPIFY_JS),
    "/cart.js": (200, b'{"token":"t","item_count":0,"items":[],"currency":"USD"}'),   # the store's currency: the resolver never guesses one
    "/products/blue-mug.json": (200, b'{"product":{"id":99,"title":"Blue Mug","variants":[{"id":11,"price":"29.40"}]}}'),
    "/product/acme-trail-shoe": (200, JSONLD_PAGE),
    "/product/zed-widget-pro": (200, JS_PAGE),
    "/product/protected-thing": (403, CHALLENGE_PAGE),
    "/blog/best-running-shoes": (200, ARTICLE_PAGE),
}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body = PAGES.get(self.path, (404, b"not found"))
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def shop(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_port

    async def guard(url):
        return f"127.0.0.1:{port}" in url

    from app.services import image_resolver
    monkeypatch.setattr(cascade_module, "is_safe_url_host_async", guard)
    monkeypatch.setattr(image_resolver, "is_safe_url_host_async", guard)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", False)   # the registry tier has its own tests; here it would only add minutes
    yield lambda path: f"http://127.0.0.1:{port}{path}"
    server.shutdown()


async def _scrape(url):
    import asyncio
    return await asyncio.wait_for(ScraperCascade().scrape(url), 150)


@pytest.mark.asyncio
async def test_structured_data_page_yields_the_real_price(shop):
    data, layer = await _scrape(shop("/product/acme-trail-shoe"))
    assert data is not None, f"no data (layer={layer})"
    assert data.price == 79.0 and data.currency == "USD"
    assert "Acme" in data.title


@pytest.mark.skipif(not browser_setup.playwright_ready(), reason="no Chromium installed: python scripts/install_browsers.py playwright")
@pytest.mark.asyncio
async def test_javascript_rendered_price_is_found_by_escalating_to_a_browser(shop):
    data, layer = await _scrape(shop("/product/zed-widget-pro"))
    assert data is not None, f"no data (layer={layer})"
    assert data.price == 49.99, f"price={data.price} via {layer}"
    assert layer.startswith("L4"), f"a plain fetch cannot see this price, so a browser layer must have produced it (got {layer})"


@pytest.mark.asyncio
async def test_shopify_store_api_supplies_the_price_in_the_right_unit(shop):
    """The page is an empty shell; Shopify's own /products/<handle>.js is in minor units (2940 == 29.40)."""
    data, layer = await _scrape(shop("/products/blue-mug"))
    assert data is not None, f"no data (layer={layer})"
    assert data.price == 29.40, f"price={data.price} via {layer} (cents must be converted, not shown as 2940)"
    assert "Blue Mug" in data.title


@pytest.mark.asyncio
async def test_bot_challenge_page_is_not_turned_into_a_product(shop):
    data, layer = await _scrape(shop("/product/protected-thing"))
    assert data is None or not data.price, f"invented a price from a challenge page: {data} via {layer}"


@pytest.mark.asyncio
async def test_article_mentioning_prices_is_not_a_product(shop):
    data, layer = await _scrape(shop("/blog/best-running-shoes"))
    assert data is None or not data.price, f"read a price out of an article: {data.price} via {layer}"


NO_PRICE_JS_PAGE = b"""<!doctype html><html><head><title>Quiet Widget</title><meta property="og:type" content="product"></head>
<body><h1 itemprop="name">Quiet Widget</h1><div id="p">Loading...</div><button class="add-to-cart">Add to cart</button>
<script>setTimeout(function(){document.getElementById('p').textContent='RENDERED-BY-JS-MARKER';}, 300);</script></body></html>"""
PAGES["/product/quiet-widget"] = (200, NO_PRICE_JS_PAGE)
PAGES["/product/quiet-widget-static"] = (200, ARTICLE_PAGE)


@pytest.mark.asyncio
async def test_failed_scrape_keeps_the_page_a_plain_fetch_saw(shop):
    """The coverage harness diagnoses failures from this page, so it must be there even when no browser layer ran."""
    from app.scraper.cascade import LAST_SEEN_PAGE

    async def run():
        result = await ScraperCascade().scrape(shop("/product/quiet-widget-static"))
        return result, LAST_SEEN_PAGE.get()

    (data, _layer), seen = await run()
    assert data is None or not data.price
    assert "Ten best running shoes" in seen


@pytest.mark.skipif(not browser_setup.playwright_ready(), reason="no Chromium installed: python scripts/install_browsers.py playwright")
@pytest.mark.asyncio
async def test_failed_scrape_keeps_the_browser_rendered_page(shop):
    """No price anywhere, so the scrape fails; the page kept for diagnosis must be the RENDERED one (the JS marker exists only after scripts ran)."""
    import asyncio
    from app.scraper.cascade import LAST_SEEN_PAGE

    async def run():
        result = await asyncio.wait_for(ScraperCascade().scrape(shop("/product/quiet-widget")), 150)
        return result, LAST_SEEN_PAGE.get()

    (data, _layer), seen = await run()
    assert data is None or not data.price
    assert "RENDERED-BY-JS-MARKER" in seen, "the harness would diagnose a weaker page than the one the browser layer rendered"


@pytest.mark.asyncio
async def test_tool_tier_stops_after_real_pages_without_a_price(shop, monkeypatch):
    """A page that rendered fine and states no price must not be fed to every registry tool in turn."""
    from app.scraper import browser_tools

    calls = []

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        calls.append(name)
        page = ("<html><head><title>Quiet Widget</title></head><body><h1>Quiet Widget</h1>"
                + "<p>A sturdy widget for everyday use, with a long description that a real storefront would carry.</p>" * 40
                + '<button class="add-to-cart">Add to cart</button></body></html>')
        return browser_tools.ToolResult(page, url, {}, [])

    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 1)   # one at a time: the stop is then exactly after the second page
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fake1", "fake2", "fake3", "fake4"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    await _scrape(shop("/product/quiet-widget"))
    assert calls == ["fake1", "fake2"], calls


RENDERED_PRICE_PAGE = ("<html><head><title>Zed Widget Pro</title><meta property=\"og:type\" content=\"product\"></head><body><h1 itemprop=\"name\">Zed Widget Pro</h1>"
                       "<div class=\"product-price\"><span class=\"price\">$49.99</span></div><button id=\"add-to-cart\" class=\"add-to-cart\">Add to cart</button>"
                       + "<p>A sturdy widget for everyday use, with a long description that a real storefront would carry.</p>" * 40 + "</body></html>")


@pytest.mark.asyncio
async def test_browser_tiers_race_and_the_first_price_wins_while_the_others_are_stopped(shop, monkeypatch):
    import asyncio
    import time
    from app.scraper import browser_tools

    cancelled = []

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        try:
            if name == "fakefast":
                await asyncio.sleep(0.5)
                return browser_tools.ToolResult(RENDERED_PRICE_PAGE, url, {}, [])
            await asyncio.sleep(30)   # a wall that never answers
            return browser_tools.ToolResult("", url, {}, [])
        except asyncio.CancelledError:
            cancelled.append(name)
            raise

    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 3)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_STAGGER_SECONDS", 0.2)
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fakeslow1", "fakefast", "fakeslow2"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    started = time.monotonic()
    data, layer = await _scrape(shop("/product/zed-widget-pro"))
    assert data is not None and data.price == 49.99 and layer == "L4_FAKEFAST", (data, layer)
    assert time.monotonic() - started < 20, "the slow participants must not delay the winner"
    assert sorted(cancelled) == ["fakeslow1", "fakeslow2"], cancelled


@pytest.mark.asyncio
async def test_participants_start_one_after_another_not_all_at_once(shop, monkeypatch):
    """A store is never shown several browsers in the same instant: a quick first answer means the others never start."""
    import asyncio
    from app.scraper import browser_tools

    started = []

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        started.append(name)
        await asyncio.sleep(0.3)
        return browser_tools.ToolResult(RENDERED_PRICE_PAGE, url, {}, [])

    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 3)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_STAGGER_SECONDS", 5.0)
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fakea", "fakeb", "fakec"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    data, layer = await _scrape(shop("/product/zed-widget-pro"))
    assert data is not None and data.price == 49.99 and started == ["fakea"], (started, layer)


@pytest.mark.asyncio
async def test_a_store_that_challenged_every_participant_is_left_alone_for_a_while(shop, monkeypatch):
    from app.scraper import browser_tools

    calls = []
    challenge = "<html><head><title>Just a moment...</title></head><body>Checking your browser before accessing the site. cf-browser-verification</body></html>"

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        calls.append(name)
        return browser_tools.ToolResult(challenge, url, {}, [])

    cascade_module._WALL_COOLDOWN.clear()
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 2)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_STAGGER_SECONDS", 0.1)
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fake1", "fake2", "fake3"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    await _scrape(shop("/product/zed-widget-pro"))
    first_round = len(calls)
    assert first_round >= 2
    await _scrape(shop("/product/zed-widget-pro"))
    assert len(calls) == first_round, "the second scrape must not touch the walled store again within the cool-down"
    cascade_module._WALL_COOLDOWN.clear()


@pytest.mark.asyncio
async def test_a_wall_met_by_the_http_tiers_is_not_reported_when_a_browser_then_rendered_a_real_page(shop, monkeypatch):
    """The plain fetch got a challenge (403), a browser then loaded the real page, which has no readable price: that is a gap, not a block."""
    from app.scraper import browser_tools

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        page = ("<html><head><title>Protected Thing</title></head><body><h1>Protected Thing</h1>"
                + "<p>A long description of the thing that a real storefront would carry, without a price anywhere.</p>" * 40 + "</body></html>")
        return browser_tools.ToolResult(page, url, {}, [])

    cascade_module._WALL_COOLDOWN.clear()
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 1)
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fake1"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    data, layer = await _scrape(shop("/product/protected-thing"))
    assert data is None and layer == "FAILED", layer


@pytest.mark.asyncio
async def test_a_store_that_walled_the_plain_http_tiers_is_not_asked_by_them_again(shop, monkeypatch):
    """Each refusal is one more bot signal: after a wall, the next scrape goes straight to the browser tier."""
    from app.scraper import browser_tools
    from app.scraper.session_manager import session_manager

    calls = {"curl": 0, "browser": 0}
    original = ScraperCascade._layer_2_curl_cffi

    async def counting(self, url, proxy):
        calls["curl"] += 1
        return await original(self, url, proxy)

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100):
        calls["browser"] += 1
        return browser_tools.ToolResult("<html><head><title>x</title></head><body>" + "<p>no price anywhere in this long page of text.</p>" * 60 + "</body></html>", url, {}, [])

    monkeypatch.setattr(ScraperCascade, "_layer_2_curl_cffi", counting)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(cascade_module.settings, "BROWSER_TOOL_PARALLEL", 1)
    monkeypatch.setattr(browser_tools, "is_available", lambda name: name.startswith("fake"))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, preferred, vendor: ["fake1"])
    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)
    cascade_module._WALL_COOLDOWN.clear()
    url = shop("/product/protected-thing")   # answers 403 with a challenge page
    await _scrape(url)
    assert calls["curl"] == 1 and session_manager.recently_walled(url.split("/product")[0].removeprefix("http://"), 6)
    await _scrape(url)
    assert calls["curl"] == 1, "the second scrape must not ask the plain HTTP tier again"
    assert calls["browser"] >= 1
    monkeypatch.setattr(cascade_module.settings, "WALL_MEMORY_HOURS", 0)   # switched off: the plain tier is asked again
    await _scrape(url)
    assert calls["curl"] == 2
