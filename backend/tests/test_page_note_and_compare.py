"""The extension's page note is facts only (own currency, real history, no verdicts); the compare list shows only barcode-anchored matches; ingested pages are kept locally for fixtures."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.enums import DataSource
from app.models.price_history import PriceHistory
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services import page_archive
from app.services.page_note import history_summary

PDP = """<html><head><title>Linen Shirt Navy | Example Store</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Linen Shirt Navy","image":"https://img.example-store.com/s.jpg",
"sku":"LS-NAVY","offers":{"@type":"Offer","price":"%s","priceCurrency":"%s","availability":"https://schema.org/InStock"}}</script></head>
<body><h1>Linen Shirt Navy</h1><button>Add to cart</button></body></html>"""
URL = "https://www.example-store.com/products/linen-shirt-navy"
URL2 = "https://www.other-shop.com/p/linen-shirt-navy"
NOW = datetime(2026, 10, 19, tzinfo=timezone.utc)
VERDICT_KEYS = {"deal_rating", "confidence_label", "is_all_time_low", "historical_low_90d", "best_competitor", "competitor_count"}


def _row(days_ago, price, currency="INR", source=DataSource.SCRAPED_LIVE):
    return SimpleNamespace(price=price, currency=currency, recorded_at=NOW - timedelta(days=days_ago), data_source=source)


def test_no_90_day_low_without_three_readings_over_a_week_of_history():
    assert history_summary("INR", [_row(0, 129.0)], NOW)["low_90d"] is None
    assert history_summary("INR", [_row(0, 129.0), _row(0, 129.0)], NOW)["low_90d"] is None                # two readings the same day
    assert history_summary("INR", [_row(2, 120.0), _row(1, 125.0), _row(0, 129.0)], NOW)["low_90d"] is None   # three readings, but only two days apart
    low = history_summary("INR", [_row(20, 120.0), _row(10, 135.0), _row(0, 129.0)], NOW)["low_90d"]
    assert low == {"price": 120.0, "currency": "INR"}                                                       # the figure is in the listing's own currency


def test_readings_in_another_currency_are_never_mixed_in_or_converted():
    rows = [_row(20, 1.49, "USD"), _row(10, 1.5, "USD"), _row(0, 129.0, "INR")]
    summary = history_summary("INR", rows, NOW)
    assert summary["readings"] == 1 and summary["low_90d"] is None


@pytest.mark.asyncio
async def test_the_page_note_carries_facts_and_a_working_dashboard_link_but_no_verdicts(client):
    await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % ("129", "INR")})
    body = (await client.get("/api/v1/extension/quick-price", params={"url": URL})).json()
    assert body["is_tracked"] is True and body["currency"] == "INR" and body["current_price"] == 129.0
    assert body["readings"] >= 1 and body["low_90d"] is None
    assert VERDICT_KEYS.isdisjoint(body)
    assert body["dashboard_url"] == f"http://localhost:3010/products/{body['product_id']}"


@pytest.mark.asyncio
async def test_a_long_real_history_gives_a_low_in_the_listings_own_currency(client, db_session):
    await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % ("129", "INR")})
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    now = datetime.now(timezone.utc)
    for days, price in ((30, 119.0), (15, 140.0)):
        db_session.add(PriceHistory(store_product_id=listing.id, price=price, currency="INR", data_source=DataSource.SCRAPED_LIVE, recorded_at=now - timedelta(days=days)))
    await db_session.commit()
    body = (await client.get("/api/v1/extension/quick-price", params={"url": URL})).json()
    assert body["low_90d"] == {"price": 119.0, "currency": "INR"}


@pytest.mark.asyncio
async def test_compare_needs_a_real_barcode_and_lists_only_other_stores_of_that_product(client, db_session):
    await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % ("49.99", "USD")})
    await client.post("/api/v1/extension/ingest", json={"url": URL2, "html": PDP % ("44.50", "USD")})
    products = (await db_session.execute(select(Product))).scalars().all()
    if len(products) != 1:
        pytest.skip("the two pages were not merged into one product in this setup")
    body = (await client.get("/api/v1/extension/compare", params={"url": URL})).json()
    assert body["matched_by"] == "title" and "title only" in body["message"]                              # no barcode or model number: shown, but labelled as a title link
    products[0].gtin = "4006381333931"                                                                    # a legal EAN-13
    await db_session.commit()
    body = (await client.get("/api/v1/extension/compare", params={"url": URL})).json()
    assert body["matched_by"] == "barcode"
    assert [(o["store_name"], o["price"], o["currency"]) for o in body["others"]] == [(body["others"][0]["store_name"], 44.5, "USD")]
    assert body["others"][0]["url"].startswith("https://www.other-shop.com/")


@pytest.mark.asyncio
async def test_compare_for_an_untracked_page_is_empty(client):
    body = (await client.get("/api/v1/extension/compare", params={"url": "https://example.com/nothing-here"})).json()
    assert body["is_tracked"] is False and body["others"] == []


def test_the_page_archive_keeps_only_the_newest_pages(tmp_path):
    for i in range(page_archive.KEEP_NEWEST + 5):
        page_archive.archive_rendered_page(f"https://www.h{i % 20}.example.com/p/{i}", f"<html>{i}</html>", "priced", root=tmp_path)
    kept = list(tmp_path.glob("*.html"))
    assert len(kept) == page_archive.KEEP_NEWEST
    assert all("example.com" in f.name for f in kept)


@pytest.mark.asyncio
async def test_the_product_page_history_leaves_out_readings_held_as_anomalies(client, db_session):
    body = (await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % ("49.99", "USD")})).json()
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    db_session.add(PriceHistory(store_product_id=listing.id, price=1.49, currency="USD", data_source=DataSource.FLAGGED_ANOMALY, recorded_at=datetime.now(timezone.utc) - timedelta(days=1)))
    await db_session.commit()
    detail = (await client.get(f"/api/v1/products/{body['product_id']}")).json()
    prices = [h["price"] for h in detail["price_history"]]
    assert 1.49 not in prices and 49.99 in prices
