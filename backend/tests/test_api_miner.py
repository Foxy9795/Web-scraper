"""API Miner: a recipe is mined only from an unambiguous price call, and replayed only while it still holds."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.core.config import settings
from app.scraper import api_miner
from app.scraper.base_parser import ScrapedData

PRODUCT_URL = "https://shop.example/p/acme-trail-shoe-123456"
TITLE = "Acme Trail Shoe Waterproof"


def page_with(*calls):
    return "<html><body>" + api_miner.embed(list(calls)) + "</body></html>"


def data(price=89.5):
    return ScrapedData(title=TITLE, price=price, currency="USD")


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))


GOOD = ("https://shop.example/api/product/123456", json.dumps({"product": {"name": TITLE, "pricing": {"currentPrice": 89.5, "listPrice": 120.0}}}))


def test_a_unique_price_call_naming_the_product_becomes_a_recipe():
    recipe = api_miner.mine(page_with(GOOD), PRODUCT_URL, data())
    assert recipe and recipe["url"] == GOOD[0] and recipe["price_path"] == ["product", "pricing", "currentPrice"]


def test_the_list_price_is_never_mined_as_the_price():
    call = ("https://shop.example/api/p/1", json.dumps({"name": TITLE, "listPrice": 89.5}))
    assert api_miner.mine(page_with(call), PRODUCT_URL, data()) is None


def test_two_calls_stating_the_price_are_ambiguous_and_mine_nothing():
    second = ("https://shop.example/api/other/9", json.dumps({"name": TITLE, "price": 89.5}))
    assert api_miner.mine(page_with(GOOD, second), PRODUCT_URL, data()) is None


def test_a_call_about_another_product_is_not_a_recipe():
    other = ("https://shop.example/api/product/999", json.dumps({"name": "Garden Hose 25ft", "price": 89.5}))
    assert api_miner.mine(page_with(other), PRODUCT_URL, data()) is None


def test_a_third_party_call_is_ignored():
    foreign = ("https://tracker.example.net/c", json.dumps({"name": TITLE, "price": 89.5}))
    assert api_miner.mine(page_with(foreign), PRODUCT_URL, data()) is None


class _Handler(BaseHTTPRequestHandler):
    price = 89.5
    status = 200

    def do_GET(self):
        body = json.dumps({"product": {"name": TITLE, "pricing": {"currentPrice": type(self).price}}}).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def endpoint(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _Handler.price, _Handler.status = 89.5, 200

    async def allow(url):
        return f"127.0.0.1:{server.server_port}" in url

    monkeypatch.setattr("app.services.image_resolver.is_safe_url_host_async", allow)
    yield f"http://127.0.0.1:{server.server_port}/api/product/123456"
    server.shutdown()


def recipe_for_endpoint(url):
    return {"url": url, "price_path": ["product", "pricing", "currentPrice"], "title_tokens": api_miner._title_tokens(TITLE), "title": TITLE,
            "currency": "USD", "price": 89.5, "failures": 0}


@pytest.mark.asyncio
async def test_replay_reads_the_current_price_over_plain_http(endpoint):
    api_miner.remember(PRODUCT_URL, recipe_for_endpoint(endpoint))
    _Handler.price = 84.0
    got = await api_miner.replay(PRODUCT_URL)
    assert got and got.price == 84.0 and got.currency == "USD" and got.resolution_layer == api_miner.LAYER and got.price_source == "OFFICIAL_API"
    assert got.in_stock_known is False   # the price call is not read for stock


@pytest.mark.asyncio
async def test_an_implausible_jump_is_a_failure_and_two_failures_drop_the_recipe(endpoint):
    api_miner.remember(PRODUCT_URL, recipe_for_endpoint(endpoint))
    _Handler.price = 8950.0   # a different unit or a different product: not believable next to 89.50
    assert await api_miner.replay(PRODUCT_URL) is None
    assert api_miner.recipe_for(PRODUCT_URL)["failures"] == 1
    assert await api_miner.replay(PRODUCT_URL) is None
    assert api_miner.recipe_for(PRODUCT_URL) is None


@pytest.mark.asyncio
async def test_no_recipe_means_no_request():
    assert await api_miner.replay(PRODUCT_URL) is None


def test_replayed_result_passes_the_trust_gate():
    from app.scraper.cascade import ScraperCascade
    scraped = ScrapedData(title=TITLE, price=84.0, currency="USD", url=PRODUCT_URL, resolved_url=PRODUCT_URL, resolution_layer=api_miner.LAYER,
                          price_source="OFFICIAL_API", identity_verified=True)
    assert ScraperCascade._gate(scraped, PRODUCT_URL, "shop.example", "OFFICIAL_API") is not None


def test_a_graphql_call_is_never_mined_because_it_cannot_be_repeated_as_a_get():
    call = ("https://shop.example/api/graphql", json.dumps({"data": {"product": {"name": TITLE, "price": 89.5}}}))
    assert api_miner.mine(page_with(call), PRODUCT_URL, data()) is None


def test_a_price_found_at_a_list_index_is_never_mined():
    call = ("https://shop.example/api/search?q=shoe", json.dumps({"results": [{"name": TITLE, "price": 89.5}, {"name": "Other shoe", "price": 91.0}]}))
    assert api_miner.mine(page_with(call), PRODUCT_URL, data()) is None


def test_a_third_party_host_under_the_same_public_suffix_is_not_the_same_site():
    url = "https://www.jdsports.co.uk/product/blue-trainer-123456/"
    foreign = ("https://tracker.other-brand.co.uk/c", json.dumps({"name": TITLE, "price": 89.5}))
    assert api_miner.mine(page_with(foreign), url, data()) is None
    own = ("https://api.jdsports.co.uk/products/123456", json.dumps({"product": {"name": TITLE, "price": 89.5}}))
    assert api_miner.mine(page_with(own), url, data()) is not None


def test_an_unreadable_recipe_file_is_never_overwritten(tmp_path, monkeypatch):
    path = tmp_path / "api_recipes.json"
    path.write_text('{"https://keep.example/p/1": {"url": "x"}', encoding="utf-8")   # damaged / half-written by another process
    monkeypatch.setattr(api_miner, "_store_path", lambda: str(path))
    api_miner.remember(PRODUCT_URL, {"url": "https://shop.example/api/p", "price_path": ["a"], "title_tokens": [], "title": "t", "currency": "USD", "price": 1.0})
    assert path.read_text(encoding="utf-8") == '{"https://keep.example/p/1": {"url": "x"}'
    assert api_miner.recipe_for(PRODUCT_URL) is None
