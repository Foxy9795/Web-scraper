import pytest
from app.models.enums import DataSource
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.services.audit import audit_engine


@pytest.mark.asyncio
async def test_data_provenance_and_audit(test_db):
    # Create a store
    store = Store(name="Test Store", domain="teststore.com", slug="test-store")
    test_db.add(store)
    await test_db.commit()
    await test_db.refresh(store)

    # Create a canonical product
    product = Product(
        title="Flagship Smartphone 256GB",
        canonical_slug="flagship-smartphone-256gb",
        category="Electronics"
    )
    test_db.add(product)
    await test_db.commit()
    await test_db.refresh(product)

    # Create listing with SCRAPED_LIVE provenance
    listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url="https://teststore.com/item/smartphone",
        current_price=899.99,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE,
        rating=4.5,
        review_count=120
    )
    test_db.add(listing)
    await test_db.commit()
    await test_db.refresh(listing)

    # Create corresponding PriceHistory
    history = PriceHistory(
        store_product_id=listing.id,
        price=899.99,
        currency="USD",
        data_source=DataSource.SCRAPED_LIVE
    )
    test_db.add(history)
    await test_db.commit()

    # Run audit
    report = await audit_engine.run_full_audit(test_db)
    assert report["is_healthy"] is True
    assert len(report["currency_mismatches"]) == 0
    assert len(report["unmerged_products"]) == 0
    assert len(report["guardrail_issues"]) == 0
    assert report["provenance_issues"]["live_scraped_count"] == 1
    assert len(report["provenance_issues"]["manual_overrides"]) == 0


@pytest.mark.asyncio
async def test_audit_detects_forbidden_fallbacks(test_db):
    store = Store(name="Mock Store", domain="mockstore.com", slug="mock-store")
    product = Product(title="Test Product", canonical_slug="test-product")
    test_db.add_all([store, product])
    await test_db.commit()
    await test_db.refresh(store)
    await test_db.refresh(product)

    # Inject forbidden $299.99 / $349.99 fallback signature
    bad_listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url="https://mockstore.com/bad-item",
        current_price=299.99,
        original_price=349.99,
        currency="USD",
        rating=4.7,
        review_count=185,
        data_source=DataSource.MANUAL_OVERRIDE
    )
    test_db.add(bad_listing)
    await test_db.commit()

    report = await audit_engine.run_full_audit(test_db)
    assert report["is_healthy"] is False
    assert len(report["guardrail_issues"]) > 0
    assert len(report["provenance_issues"]["manual_overrides"]) == 1
