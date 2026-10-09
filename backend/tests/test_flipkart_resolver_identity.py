"""Flipkart search-card answers must carry the URL's own item id (a T-shirt URL used to come back as another brand's T-shirt)."""
import asyncio
import json

from app.scraper import enterprise_api_resolvers as ear


def _page(cards):
    state = {"pageDataV4": {"page": {"data": {"10003": [{"widget": {"data": {"products": [
        {"productInfo": {"value": {"itemId": c["itm"].upper(), "titles": {"title": c["title"]},
                                   "pricing": {"finalPrice": {"value": c["price"]}, "mrp": {"value": c["mrp"]}}}}} for c in cards]}}}]}}}}
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(state)};</script></html>"


class _Resp:
    status_code = 200

    def __init__(self, text):
        self.text = text


class _S:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _resolve(monkeypatch, cards, url):
    async def get(*a, **k):
        return _Resp(_page(cards))
    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _S())
    monkeypatch.setattr(ear, "get_with_retry", get)
    return asyncio.run(ear.EnterpriseApiResolvers().resolve_flipkart(url))


URL = "https://www.flipkart.com/solaceactive-solid-men-round-neck-reversible-maroon-t-shirt/p/itm007f14f7e973f"


def test_card_with_another_item_id_is_refused(monkeypatch):
    assert _resolve(monkeypatch, [{"itm": "itmaaaaaaaaaaaaa", "title": "Soulhug Solid Men Round Neck Black T-Shirt", "price": 148, "mrp": 999}], URL) is None


def test_card_with_the_same_item_id_is_used_even_if_not_first(monkeypatch):
    cards = [{"itm": "itmaaaaaaaaaaaaa", "title": "Soulhug Solid Men Round Neck Black T-Shirt", "price": 148, "mrp": 999},
             {"itm": "itm007f14f7e973f", "title": "SOLACEACTIVE Solid Men Round Neck Reversible Maroon T-Shirt", "price": 299, "mrp": 1499}]
    d = _resolve(monkeypatch, cards, URL)
    assert d.price == 299.0 and "SOLACEACTIVE" in d.title and d.identity_verified and not d.in_stock_known
