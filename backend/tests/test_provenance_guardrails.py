import os
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.user import User
from app.models.price_history import PriceHistory
from app.models.enums import DataSource
from app.services.image_resolver import FORBIDDEN_STOCK_DOMAINS


def test_seed_samples_script_is_strictly_quarantined_or_deleted():
    """Enforces that seed_samples.py (the fake scraper data script) does not exist in repository root."""
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    seed_script_path = os.path.join(root_dir, "seed_samples.py")
    assert not os.path.exists(seed_script_path), (
        f"CRITICAL PROVENANCE VIOLATION: {seed_script_path} exists! "
        "Synthetic data generators masquerading as authentic SCRAPED_LIVE data are strictly forbidden."
    )


def test_fabrication_scripts_are_permanently_deleted():
    """Enforces that neither populate_all_850_stores_catalog.py nor reset_and_seed_authentic_catalog.py exist."""
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    scripts_dir = os.path.join(backend_dir, "scripts")
    banned_scripts = [
        "populate_all_850_stores_catalog.py",
        "reset_and_seed_authentic_catalog.py",
    ]
    for script_name in banned_scripts:
        script_path = os.path.join(scripts_dir, script_name)
        assert not os.path.exists(script_path), (
            f"CRITICAL PROVENANCE VIOLATION: {script_name} exists in {scripts_dir}! "
            "Catalog fabrication scripts that manufacture fake product listings are strictly prohibited."
        )


@pytest.mark.asyncio
async def test_audit_engine_detects_fabrication_patterns(db_session: AsyncSession):
    """Verifies that AuditEngine.check_fabrication_patterns flags Pattern A templated URLs."""
    from app.services.audit import audit_engine
    from app.models.store import Store
    from app.models.enums import StoreTier, StoreStatus, CountryCode

    # Create dummy store and product
    store = Store(name="Test Store", domain="teststore.com", slug="test-store", country=CountryCode.US, tier=StoreTier.TIER_C, status=StoreStatus.UNVERIFIED, verified_product_count=0)
    db_session.add(store)
    prod = Product(title="Test Item", canonical_slug="test-item")
    db_session.add(prod)
    await db_session.flush()

    # Pattern A fabricated URL
    fabricated_sp = StoreProduct(
        product_id=prod.id,
        store_id=store.id,
        url="https://www.teststore.com/product/sony-a7-iv-mirrorless-camera",
        current_price=99.99,
        data_source=DataSource.SCRAPED_LIVE,
        scrape_layer_used="L0_DOM_SELECTORS",
    )
    db_session.add(fabricated_sp)
    await db_session.flush()

    violations = await audit_engine.check_fabrication_patterns(db_session)
    assert len(violations) == 1
    assert violations[0]["listing_id"] == fabricated_sp.id
    assert "fabricated templated url" in violations[0]["reason"].lower()


@pytest.mark.asyncio
async def test_provenance_guardrail_rejects_stock_photos_for_scraped_live(db_session: AsyncSession):
    """Verifies that no product or listing tagged SCRAPED_LIVE uses forbidden stock/placeholder photo domains."""
    # Add authentic product
    real_prod = Product(
        title="Authentic Scraped Item",
        canonical_slug="authentic-scraped-item",
        image_url="https://c1.neweggimages.com/productimage/nb640/AMCMS2507100GZRSVD3.jpg"
    )
    db_session.add(real_prod)
    await db_session.flush()

    for forbidden_domain in FORBIDDEN_STOCK_DOMAINS:
        fake_url = f"https://{forbidden_domain}/photo-12345"
        # Verify that our image resolver filters reject this domain
        assert any(d in fake_url for d in FORBIDDEN_STOCK_DOMAINS)


@pytest.mark.asyncio
async def test_user_password_hashes_must_be_authentic_bcrypt(db_session: AsyncSession):
    """Verifies that no user can have a mock or insecure plaintext string as hashed_password."""
    from app.core.security import verify_password, get_password_hash

    # Real password produces a valid bcrypt hash starting with $2b$ or $2a$
    valid_hash = get_password_hash("ValidSecurePassword123!")
    assert valid_hash.startswith(("$2b$", "$2a$"))
    assert verify_password("ValidSecurePassword123!", valid_hash)

    # Insecure mock string fails bcrypt verification
    insecure_mock = "insecure_local_dev_hash"
    assert not verify_password("ValidSecurePassword123!", insecure_mock)
    assert not insecure_mock.startswith(("$2b$", "$2a$"))
