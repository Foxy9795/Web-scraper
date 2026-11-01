import pytest
import csv
import io
from app.services.exporter import (
    generate_products_csv,
    generate_history_csv,
    generate_full_backup_json
)
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.enums import DataSource
from sqlalchemy import select


def test_generate_products_csv():
    products = [
        {
            "id": 1,
            "title": "Apple AirPods Pro (2nd Gen)",
            "store_name": "Amazon",
            "price": 189.99,
            "mrp": 249.99,
            "discount_pct": 24.0,
            "currency": "USD",
            "status": "ACTIVE",
            "url": "https://www.amazon.com/dp/B0BDHW48WW",
            "image_url": "https://m.media-amazon.com/images/I/61SUj2aKoEL._AC_SL1500_.jpg",
            "provenance": "LIVE_SCRAPED"
        }
    ]
    csv_str = generate_products_csv(products)
    reader = csv.reader(io.StringIO(csv_str))
    rows = list(reader)

    assert len(rows) == 2
    assert "Product ID" in rows[0]
    assert "MRP (Original)" in rows[0]
    assert "Discount %" in rows[0]
    assert rows[1][1] == "Apple AirPods Pro (2nd Gen)"
    assert rows[1][3] == "189.99"
    assert rows[1][4] == "249.99"
    assert rows[1][5] == "-24.0%"


def test_generate_history_csv():
    history = [
        {"timestamp": "2026-08-01T10:00:00Z", "price": 249.99, "data_source": "scraped_live", "scrape_layer": "layer1_tls"},
        {"timestamp": "2026-08-15T12:00:00Z", "price": 189.99, "data_source": "scraped_live", "scrape_layer": "layer1_tls"}
    ]
    csv_str = generate_history_csv("Apple AirPods Pro", history, "USD")
    reader = csv.reader(io.StringIO(csv_str))
    rows = list(reader)

    assert len(rows) == 3
    assert rows[0] == ["Timestamp (UTC)", "Tracked Price", "Currency", "Data Source Provenance", "Scrape Layer", "Product Title", "Store"]
    assert rows[1][1] == "249.99"
    assert rows[1][3] == "scraped_live"
    assert rows[2][1] == "189.99"


@pytest.mark.asyncio
async def test_export_api_endpoints(client, test_db, auth_headers):
    # 0. Unauthenticated full permission access
    assert (await client.get("/api/v1/export/products/csv")).status_code == 200
    assert (await client.get("/api/v1/export/backup/json")).status_code == 200

    # Retrieve a seeded store
    store = (await test_db.execute(select(Store))).scalars().first()
    assert store is not None

    # Seed a product with listing
    product = Product(
        title="Nike Air Force 1 '07",
        canonical_slug="nike-air-force-1-07",
        category="Footwear",
        image_url="https://static.nike.com/a/images/t_PDP_1728_v1/f_auto,q_auto:eco/b7d9211c-26e7-431a-ac24-b0540fb3c00f/AIR+FORCE+1+%2707.png"
    )
    test_db.add(product)
    await test_db.commit()
    await test_db.refresh(product)

    listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url="https://www.nike.com/t/air-force-1-07",
        current_price=115.0,
        original_price=130.0,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    test_db.add(listing)
    await test_db.commit()

    # 1. Test CSV export endpoint authenticated
    res_csv = await client.get("/api/v1/export/products/csv", headers=auth_headers)
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers["content-type"]
    assert "Nike Air Force 1" in res_csv.text

    # 2. Test JSON backup endpoint authenticated
    res_json = await client.get("/api/v1/export/backup/json", headers=auth_headers)
    assert res_json.status_code == 200
    data = res_json.json()
    assert data["version"] == "5.0"
    assert data["stats"]["products_count"] >= 1
