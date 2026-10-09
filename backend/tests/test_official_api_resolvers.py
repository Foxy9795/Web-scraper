"""First-party API resolvers (scraper/official_api_resolvers.py), tested against RECORDED real responses."""
import asyncio
import copy
import json
from pathlib import Path

import pytest

from app.scraper import official_api_resolvers as oar

FIX = Path(__file__).parent / "fixtures" / "official_api"
TARGET_URL = "https://www.target.com/p/airpods-pro-2nd-generation-with-magsafe-case-usb-c/-/A-85978622"
BESTBUY_URL = "https://www.bestbuy.com/site/sony-wh-1000xm5/6505727.p?skuId=6505727"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_target_response_parses_to_a_verified_result_with_unknown_stock():
    data = oar.parse_target_redsky(_load("target_redsky_85978622.json"), "85978622", TARGET_URL)
    assert data is not None
    assert (data.price, data.currency, data.price_source, data.identity_verified) == (249.99, "USD", "OFFICIAL_API", True)
    assert data.title.startswith("Apple AirPods Pro 2") and data.brand == "Apple" and data.sku == "85978622"
    assert data.original_price is None            # list price equals the price: no discount is invented
    assert data.in_stock_known is False           # the endpoint carries no inventory: stock must stay UNKNOWN
    assert data.shipping_cost is None and data.seller_name is None and data.condition is None


def test_target_identity_mismatch_gives_no_result():
    assert oar.parse_target_redsky(_load("target_redsky_85978622.json"), "11111111", TARGET_URL) is None


def test_target_missing_title_or_price_gives_no_result():
    payload = _load("target_redsky_85978622.json")
    no_title = copy.deepcopy(payload)
    no_title["data"]["product"]["item"]["product_description"]["title"] = ""
    no_price = copy.deepcopy(payload)
    no_price["data"]["product"]["price"] = {}
    assert oar.parse_target_redsky(no_title, "85978622", TARGET_URL) is None
    assert oar.parse_target_redsky(no_price, "85978622", TARGET_URL) is None


def test_target_non_usd_response_is_not_trusted():
    payload = copy.deepcopy(_load("target_redsky_85978622.json"))
    payload["data"]["product"]["price"]["formatted_current_price"] = "₹249.99"
    assert oar.parse_target_redsky(payload, "85978622", TARGET_URL) is None


def test_target_sale_price_keeps_the_list_price():
    payload = copy.deepcopy(_load("target_redsky_85978622.json"))
    payload["data"]["product"]["price"].update({"current_retail": 189.0, "reg_retail": 249.99})
    data = oar.parse_target_redsky(payload, "85978622", TARGET_URL)
    assert (data.price, data.original_price) == (189.0, 249.99)


def test_bestbuy_response_parses_with_list_price_and_real_stock_state():
    data = oar.parse_bestbuy_price_blocks(_load("bestbuy_price_blocks_6505727.json"), "6505727", BESTBUY_URL)
    assert (data.price, data.original_price, data.currency) == (298.0, 398.0, "USD")
    assert data.in_stock is True and data.in_stock_known is True      # buttonState == ADD_TO_CART
    assert data.identity_verified and data.price_source == "OFFICIAL_API"


@pytest.mark.parametrize("state,known,in_stock", [("ADD_TO_CART", True, True), ("SOLD_OUT", True, False), ("COMING_SOON", False, True), ("CHECK_STORES", False, True)])
def test_bestbuy_stock_only_from_an_explicit_button_state(state, known, in_stock):
    payload = copy.deepcopy(_load("bestbuy_price_blocks_6505727.json"))
    payload[0]["sku"]["buttonState"]["buttonState"] = state
    data = oar.parse_bestbuy_price_blocks(payload, "6505727", BESTBUY_URL)
    assert data.in_stock_known is known
    if known:
        assert data.in_stock is in_stock


def test_bestbuy_identity_and_shape_checks():
    payload = _load("bestbuy_price_blocks_6505727.json")
    assert oar.parse_bestbuy_price_blocks(payload, "9999999", BESTBUY_URL) is None
    assert oar.parse_bestbuy_price_blocks({"sku": {}}, "6505727", BESTBUY_URL) is None
    assert oar.parse_bestbuy_price_blocks([], "6505727", BESTBUY_URL) is None


def test_ids_are_read_from_the_urls_that_carry_them_and_only_those():
    assert oar._tcin_from(TARGET_URL) == "85978622"
    assert oar._tcin_from("https://www.target.com/c/electronics/-/N-5xtg6") is None
    assert oar._bestbuy_sku_from(BESTBUY_URL) == "6505727"
    assert oar._bestbuy_sku_from("https://www.bestbuy.com/product/sony-wh-1000xm5/J7XSRH5CXG/sku/6505727") == "6505727"
    assert oar._bestbuy_sku_from("https://www.bestbuy.com/product/sony-wh-1000xm5/J7XSRH5CXG") is None   # no numeric sku: stay silent


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload
        self.text = json.dumps(payload) if payload is not None else ""

    def json(self):
        return self._payload


def _patch_http(monkeypatch, resp):
    async def fake_get(session, url, **kwargs):
        return resp
    monkeypatch.setattr(oar, "get_with_retry", fake_get)


def test_resolver_returns_a_result_end_to_end(monkeypatch):
    _patch_http(monkeypatch, _Resp(200, _load("target_redsky_85978622.json")))
    data = asyncio.run(oar.OfficialApiResolvers.try_resolve(TARGET_URL))
    assert data is not None and data.price == 249.99


def test_a_refused_request_is_not_worked_around(monkeypatch):
    _patch_http(monkeypatch, _Resp(403))
    assert asyncio.run(oar.OfficialApiResolvers.try_resolve(TARGET_URL)) is None


def test_other_stores_and_the_off_switch_are_ignored(monkeypatch):
    _patch_http(monkeypatch, _Resp(200, _load("target_redsky_85978622.json")))
    assert asyncio.run(oar.OfficialApiResolvers.try_resolve("https://www.example-shop.com/products/x")) is None
    monkeypatch.setattr(oar.settings, "ENABLE_OFFICIAL_API_RESOLVERS", False)
    assert asyncio.run(oar.OfficialApiResolvers.try_resolve(TARGET_URL)) is None
