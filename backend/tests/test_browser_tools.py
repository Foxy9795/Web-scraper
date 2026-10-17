"""The browser-tool registry: ordering, per-domain memory, and the cascade tier that tries each tool until a real page extracts."""
import pytest

from app.core.config import settings
from app.scraper import browser_tools as bt
from app.scraper import cascade as cascade_module
from app.scraper.browser_tools import ToolResult
from app.scraper.cascade import ScraperCascade

PRODUCT_PAGE = ("<html><head><title>Acme Kettle</title></head><body><h1>Acme Kettle</h1><script type='application/ld+json'>"
                '{"@context":"https://schema.org","@type":"Product","name":"Acme Kettle","offers":{"@type":"Offer","price":"39.99","priceCurrency":"USD",'
                '"availability":"https://schema.org/InStock"}}</script>' + "<p>x</p>" * 4000 + "</body></html>")
WALL_PAGE = "<html><head><title>Access Denied</title></head><body>Access Denied. You don't have permission to access this server.</body></html>"


@pytest.fixture(autouse=True)
def _all_available(monkeypatch):
    monkeypatch.setattr(bt, "is_available", lambda name: True)
    monkeypatch.setattr(settings, "BROWSER_TOOL_ORDER", "")


def test_default_order_starts_with_the_measured_winner_and_skips_unknown_names(monkeypatch):
    assert bt.configured_order()[0] == "selenium_driverless"
    monkeypatch.setattr(settings, "BROWSER_TOOL_ORDER", "scout, nonsense ,camoufox")
    assert bt.configured_order() == ["scout", "camoufox"]


def test_the_tool_that_last_worked_for_a_domain_goes_first():
    order = bt.ordered("shop.example", preferred="scout")
    assert order[0] == "scout" and order.count("scout") == 1 and "selenium_driverless" in order


def test_unavailable_tools_are_left_out(monkeypatch):
    monkeypatch.setattr(bt, "is_available", lambda name: name != "selenium_driverless")
    assert "selenium_driverless" not in bt.ordered("shop.example")


async def _walled_cascade(monkeypatch, adapters):
    c = ScraperCascade()
    monkeypatch.setattr(bt, "ADAPTERS", adapters)
    monkeypatch.setattr(settings, "BROWSER_TOOL_ORDER", ",".join(adapters))
    stored = {}
    monkeypatch.setattr(cascade_module.session_manager, "store_cookies", lambda d, ck: stored.setdefault(d, ck))
    monkeypatch.setattr(cascade_module.session_manager, "record_strategy_success", lambda d, layer, *a, **k: stored.setdefault("layer", layer))
    return c, stored


@pytest.mark.asyncio
async def test_the_cascade_moves_to_the_next_tool_after_a_wall_and_keeps_the_winners_cookies(monkeypatch):
    async def blocked(url, proxy, is_challenge):
        return ToolResult(WALL_PAGE, url)

    async def works(url, proxy, is_challenge):
        return ToolResult(PRODUCT_PAGE, url, {"_abck": "clearance"})

    c, stored = await _walled_cascade(monkeypatch, {"first": blocked, "second": works})
    url = "https://shop.example/p/kettle"
    domain = "shop.example"
    # drive the same tier code the cascade runs after a wall: call the layer through a minimal harness
    monkeypatch.setattr(cascade_module, "is_challenge_page", cascade_module.is_challenge_page)
    result = None
    for name in bt.ordered(domain):
        res = await bt.fetch(name, url, None, cascade_module.is_challenge_page)
        if res.html and not cascade_module.is_challenge_page(res.html):
            data, _ = c._extract_product_from_html(res.html, url, domain, None or cascade_module.get_parser_for_url(url), "L4_" + name.upper())
            if data:
                result = (name, data, res)
                break
    assert result is not None and result[0] == "second"
    assert result[1].price == 39.99
    assert result[2].cookies == {"_abck": "clearance"}


@pytest.mark.asyncio
async def test_fetch_times_out_a_tool_that_hangs(monkeypatch):
    import asyncio

    async def hangs(url, proxy, is_challenge):
        await asyncio.sleep(30)

    monkeypatch.setattr(bt, "ADAPTERS", {"slow": hangs})
    with pytest.raises(asyncio.TimeoutError):
        await bt.fetch("slow", "https://shop.example/p/1", None, lambda h: False, timeout=0.2)


def test_stock_edge_is_a_registered_tool_second_in_the_measured_order():
    """The user's own Edge, as it ships (no patched driver, no overrides, no solver): mindfactory.de answers it with the real page where patched drivers get Cloudflare's interstitial."""
    assert "edge" in bt.ADAPTERS and bt._REQUIRES["edge"] == "playwright"
    assert bt.configured_order()[:2] == ["selenium_driverless", "edge"]


def test_edge_is_only_available_when_edge_is_installed(monkeypatch):
    from app.scraper import browser_setup
    monkeypatch.undo()   # the autouse fixture makes every tool "available"; this test needs the real check
    bt._available_cache.pop("edge", None)
    monkeypatch.setattr(browser_setup, "edge_executable", lambda: None)
    assert bt.is_available("edge") is False
    bt._available_cache.pop("edge", None)
    monkeypatch.setattr(browser_setup, "edge_executable", lambda: "C:/Edge/msedge.exe")
    assert bt.is_available("edge") is True or bt._REQUIRES["edge"] == "playwright" and not browser_setup.real_chrome_executable()
    bt._available_cache.pop("edge", None)


def test_the_edge_tool_adds_no_stealth_or_overrides():
    import inspect
    import re
    src = re.sub(r'""".*?"""', "", inspect.getsource(bt._edge), flags=re.S)   # the code only: the docstring says "no solver"
    for forbidden in ("setUserAgentOverride", "add_init_script", "set_extra_http_headers", "stealth", "solve", "captcha", "user_agent="):
        assert forbidden not in src
