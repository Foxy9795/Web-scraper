"""Discovery: candidates are read from their own product page before they are stored; slow/walled stores never stall or poison the result."""
import asyncio

import pytest

from app.scraper import search_scrapers as ss
from app.scraper.base_parser import ScrapedData
from app.services import cross_store_discovery as csd


class _Product:
    title = "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition"
    brand = "ASUS"


def _fake_cascade(answers):
    class _C:
        async def scrape(self, url):
            a = answers[url]
            if isinstance(a, Exception):
                raise a
            return a, "L1_TEST"
    return _C


def _run(monkeypatch, answers):
    import app.scraper.cascade as cascade
    monkeypatch.setattr(cascade, "ScraperCascade", _fake_cascade(answers))
    return asyncio.run(csd._verify_candidates(list(answers), _Product()))


def test_same_product_page_is_verified_with_its_own_figures(monkeypatch):
    d = ScrapedData(title="ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition Graphics Card", price=1119.99, currency="CAD")
    out = _run(monkeypatch, {"https://a/1": d})
    assert out["https://a/1"] is d and d.resolution_layer == "L1_TEST"


def test_a_different_product_page_is_marked_mismatch(monkeypatch):
    d = ScrapedData(title="ASUS GeForce RTX 5080 TUF GAMING OC Graphics Card", price=1899.0, currency="USD")
    assert _run(monkeypatch, {"https://a/2": d})["https://a/2"] is csd._MISMATCH


def test_unreadable_pages_are_left_unverified(monkeypatch):
    out = _run(monkeypatch, {"https://a/3": RuntimeError("blocked"), "https://a/4": None})
    assert out == {}


def test_walmart_sponsored_links_are_unwrapped_or_dropped():
    wrapped = "/sp/track?bt=1&eventST=click&rd=https%3A%2F%2Fwww.walmart.com%2Fip%2FAsus-5060%2F123456789%3Ffoo%3D1"
    assert ss._walmart_product_href(wrapped).startswith("https://www.walmart.com/ip/Asus-5060/123456789")
    assert ss._walmart_product_href("/sp/track?bt=1&eventST=click&plmt=sp-search-middle") == ""
    assert ss._walmart_product_href("/ip/Some-Product/42") == "https://www.walmart.com/ip/Some-Product/42"


def test_a_slow_store_search_is_abandoned(monkeypatch):
    monkeypatch.setattr(ss, "_SEARCH_TASK_TIMEOUT_SECONDS", 0.05)

    async def slow():
        await asyncio.sleep(1)
        return [{"x": 1}]

    assert asyncio.run(ss._bounded(slow())) == []


@pytest.mark.parametrize("title,expect_newegg", [("ASUS Dual GeForce RTX 5060 Ti 16GB", True), ("Nike Air Zoom Pegasus Running Shoes", False)])
def test_walled_store_links_only_for_relevant_stores(monkeypatch, title, expect_newegg):
    async def none(*a, **k):
        return []
    for name in ("search_amazon_live", "search_walmart_live", "search_flipkart_live", "search_meta_stores_live", "search_bhphoto_live", "search_nike_live", "search_newegg_live", "search_platform_stores_live"):
        monkeypatch.setattr(ss, name, none)
    _, tel = asyncio.run(ss.discover_cross_store_listings(query=title, target_title=title, brand=title.split()[0], return_telemetry=True))
    stores = {l["store"] for l in tel["check_in_your_browser"]}
    assert ("Newegg" in stores) is expect_newegg and "Amazon UK" in stores
