"""Regression tests for the defects of the second Opus review (2026-11-01): brand from the domain, history CSV currency/store, settings save, list price as current price."""
import csv
import io

import pytest

from app.services.exporter import generate_history_csv
from app.services.product_identity import infer_category_and_brand


def test_brand_comes_from_the_title_first_and_the_domain_only_as_a_whole_label():
    assert infer_category_and_brand("Canon EOS R6 Mark II Mirrorless Camera", "bhphotovideo.com")[1] == "Canon"      # "hp" is inside "bhphotovideo"
    assert infer_category_and_brand("Canon EOS R6 Mark II Mirrorless Camera", "adorama.com")[1] == "Canon"
    assert infer_category_and_brand("Mens trench coat", "modells.com")[1] != "Dell"                                    # "dell" is inside "modells"
    brand = infer_category_and_brand("Laptop 15 inch", "shop.hp.com")[1]
    assert brand is None or brand.lower() == "hp"                                                                       # a whole domain label may name the brand


def test_history_csv_rows_carry_their_own_currency_and_store():
    rows = [
        {"timestamp": "2026-01-01T00:00:00", "price": 159688.0, "currency": "JPY", "data_source": "scraped_live", "scrape_layer": "L1", "store": "Shop JP"},
        {"timestamp": "2026-01-02T00:00:00", "price": 104750.0, "currency": "INR", "data_source": "scraped_live", "scrape_layer": "L1", "store": "Shop IN"},
    ]
    parsed = list(csv.DictReader(io.StringIO(generate_history_csv("Widget", rows))))
    assert [(r["Currency"], r["Store"]) for r in parsed] == [("JPY", "Shop JP"), ("INR", "Shop IN")]        # never every row labelled USD


@pytest.mark.asyncio
async def test_saving_two_settings_does_not_reset_the_rest(client, auth_headers, monkeypatch):
    from app.services import notifications
    state = {"webhook_url": "https://hooks.example.com/abc", "alert_cooldown_hours": 24, "min_drop_pct": 5.0, "desktop_notifications": True}
    monkeypatch.setattr(notifications, "load_alert_settings", lambda: dict(state))
    monkeypatch.setattr(notifications, "_SETTINGS_FILE", "NUL" if __import__("os").name == "nt" else "/dev/null")
    monkeypatch.setattr("app.api.alerts.save_alert_settings", lambda s: {**state, **s})
    res = await client.post("/api/v1/alerts/settings", json={"desktop_notifications": False, "min_drop_pct": 8.0}, headers=auth_headers)
    assert res.status_code == 200
    saved = res.json()["settings"]
    assert saved["webhook_url"] == "https://hooks.example.com/abc" and saved["alert_cooldown_hours"] == 24       # untouched fields survive
    assert saved["desktop_notifications"] is False and saved["min_drop_pct"] == 8.0


@pytest.mark.asyncio
async def test_a_sold_out_page_showing_only_the_list_price_does_not_overwrite_the_selling_price(db_session):
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.scraper.base_parser import ScrapedData
    from app.services.product_ingestion import ProductIngestionService
    from sqlalchemy import select
    url = "https://mrp-shop.example/p/widget-9"
    store = Store(name="MRP Shop", domain="mrp-shop.example", slug="mrp-shop")
    db_session.add(store)
    await db_session.flush()
    await ProductIngestionService.persist_scraped(db_session, url, "mrp-shop.example", ScrapedData(title="Widget Nine Pro", price=1299.0, currency="INR", in_stock=True, in_stock_known=True, price_source="PAGE_STRUCTURED"), "L1_HTTPX")
    await db_session.commit()
    await ProductIngestionService.persist_scraped(db_session, url, "mrp-shop.example", ScrapedData(title="Widget Nine Pro", original_price=1999.0, currency="INR", in_stock=False, price_source="PAGE_DOM"), "L1_HTTPX")
    await db_session.commit()
    listing = (await db_session.execute(select(StoreProduct).where(StoreProduct.url == url))).scalars().one()
    assert listing.current_price == 1299.0          # the MRP of 1999 never became the price


def test_a_hyphenated_domain_token_does_not_brand_every_product():
    assert infer_category_and_brand("Bose QuietComfort headphones", "sony-shop.in")[1] != "Sony"
