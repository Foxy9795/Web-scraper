"""Variants are read from the page while it is in hand (extension / scrape) and kept on the listing; the product page shows them without fetching the store again."""
import pytest

from app.services.variants_store import snapshot_from_html

URL = "https://www.example-shop.com/products/tee"
PAGE = """<html><head><title>Tee</title><script type="application/ld+json">{"@context":"https://schema.org","@type":"ProductGroup","name":"Cotton Tee","productGroupID":"tee",
"variesBy":["https://schema.org/size"],"hasVariant":[
{"@type":"Product","name":"Cotton Tee S","sku":"TEE-S","size":"S","offers":{"@type":"Offer","price":"19.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}},
{"@type":"Product","name":"Cotton Tee M","sku":"TEE-M","size":"M","offers":{"@type":"Offer","price":"19.00","priceCurrency":"USD","availability":"https://schema.org/OutOfStock"}}]}</script>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Cotton Tee","offers":{"@type":"Offer","price":"19.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script>
</head><body><h1>Cotton Tee</h1><button>Add to cart</button>""" + ("<p>filler</p>" * 40) + "</body></html>"


def test_snapshot_is_none_for_an_empty_page():
    assert snapshot_from_html("", URL) is None


@pytest.mark.asyncio
async def test_the_extension_stores_the_variants_and_the_product_page_reads_them_without_a_fetch(client, monkeypatch):
    body = (await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PAGE})).json()
    assert body["success"] is True

    async def no_fetch(self, url):
        raise AssertionError("the store must not be fetched when the page was already read")

    monkeypatch.setattr("app.scraper.cascade.ScraperCascade.fetch_html", no_fetch)
    stored = (await client.get(f"/api/v1/products/{body['product_id']}/variants", params={"stored_only": "true"})).json()
    assert stored.get("not_read_yet") is None and stored["from_page_read"] is True and stored["display_currency"] == "USD"
    assert "extras" in stored


@pytest.mark.asyncio
async def test_stored_only_never_fetches_when_nothing_was_read(client, db_session, monkeypatch):
    from app.models.product import Product
    db_session.add(Product(canonical_name="Never read", category="General"))
    await db_session.commit()
    body = (await client.get("/api/v1/products/1/variants", params={"stored_only": "true"}))
    assert body.status_code in (200, 409)       # no listing at all: 409; a listing never read: not_read_yet


def test_one_item_listed_at_several_prices_is_not_a_variant_list():
    import json
    from types import SimpleNamespace
    from app.services.variants_store import payload_from_snapshot
    same = [{"variant_id": "6428324", "title": "Xbox Series X 1TB", "options": {}, "sku": "6428324", "price": p, "currency": "USD", "in_stock": True} for p in (799.99, 759.99, 735.99)]
    snap = json.dumps({"checked_at": "2026-10-19T00:00:00+00:00", "summary": {"variants": same, "currency": "USD", "min_price": 735.99, "max_price": 799.99}, "extras": None})
    got = payload_from_snapshot(1, SimpleNamespace(url="https://x.example/p", currency="USD"), snap, "USD")
    assert got["has_variants"] is False
    real = [{"variant_id": "a", "title": "Tee S", "options": {"size": "S"}, "price": 19.0, "currency": "USD"}, {"variant_id": "b", "title": "Tee M", "options": {"size": "M"}, "price": 19.0, "currency": "USD"}]
    snap = json.dumps({"checked_at": "2026-10-19T00:00:00+00:00", "summary": {"variants": real, "currency": "USD", "min_price": 19.0, "max_price": 19.0}, "extras": None})
    assert payload_from_snapshot(1, SimpleNamespace(url="https://x.example/p", currency="USD"), snap, "USD")["has_variants"] is True


def test_the_memory_guard_blocks_browsers_only_when_memory_is_short(monkeypatch):
    from app.core.config import settings
    from app.scraper import memory_guard
    monkeypatch.setattr(settings, "MIN_FREE_MEMORY_MB", 2500)
    monkeypatch.setattr(memory_guard, "available_mb", lambda: 1200)
    assert memory_guard.low_memory() is True
    monkeypatch.setattr(memory_guard, "available_mb", lambda: 6000)
    assert memory_guard.low_memory() is False
    monkeypatch.setattr(memory_guard, "available_mb", lambda: None)
    assert memory_guard.low_memory() is False            # unreadable memory never blocks
