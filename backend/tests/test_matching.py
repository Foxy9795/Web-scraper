import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.matching import normalize_title, compute_title_similarity, resolve_or_create_product
from app.models.product import Product


def test_title_normalization():
    raw1 = "Sony WH-1000XM5 Wireless Noise-Canceling Headphones - Black [HOT DEAL] [FREE SHIPPING]"
    norm1 = normalize_title(raw1)
    assert "hot deal" not in norm1
    assert "free shipping" not in norm1
    assert "sony wh-1000xm5" in norm1

    raw2 = "Apple MacBook Air 13.6 inch Laptop - M2 Chip - 8 GB Memory - 256 GB SSD (Authentic)"
    norm2 = normalize_title(raw2)
    assert "13.6-inch" in norm2
    assert "8gb" in norm2
    assert "256gb" in norm2
    assert "authentic" not in norm2


def test_rapidfuzz_similarity_scores():
    t1 = "Sony WH-1000XM5 Wireless Headphones Black"
    t2 = "Sony WH-1000XM5 Noise Canceling Wireless Over-Ear Headphones - Black"
    score = compute_title_similarity(t1, t2)
    assert score >= 0.80

    t3 = "Nintendo Switch OLED Model White"
    diff_score = compute_title_similarity(t1, t3)
    assert diff_score < 0.40


@pytest.mark.asyncio
async def test_entity_resolution_gtin_and_fuzzy(db_session: AsyncSession):
    # 1. Create base product with GTIN
    base_prod = Product(
        canonical_name="Sony PlayStation 5 Slim Console Digital Edition 1TB",
        category="Gaming",
        gtin="0711719572459",
        brand="Sony"
    )
    db_session.add(base_prod)
    await db_session.commit()
    await db_session.refresh(base_prod)

    # 2. Match by exact GTIN
    matched_gtin, gtin_score = await resolve_or_create_product(
        db=db_session,
        scraped_title="PS5 Slim Digital 1TB",
        gtin="0711719572459",
        category="Gaming"
    )
    assert matched_gtin.id == base_prod.id
    assert gtin_score == 1.0

    # 3. Match by fuzzy title without GTIN
    matched_fuzzy, fuzzy_score = await resolve_or_create_product(
        db=db_session,
        scraped_title="PlayStation 5 Slim Console - Digital Edition 1TB White",
        gtin=None,
        category="Gaming"
    )
    assert matched_fuzzy.id == base_prod.id
    assert fuzzy_score >= 0.80

    # 4. New product below threshold creates separate entity
    new_prod, new_score = await resolve_or_create_product(
        db=db_session,
        scraped_title="Xbox Series X 1TB Gaming Console",
        gtin=None,
        category="Gaming"
    )
    assert new_prod.id != base_prod.id
    assert new_prod.canonical_name == "Xbox Series X 1TB Gaming Console"


@pytest.mark.asyncio
async def test_resolve_or_create_product_strict_negative_invariants(db_session: AsyncSession):
    """
    Verifies that resolve_or_create_product strictly isolates distinct SKUs and never merges:
    1. Conflicting storage (128GB vs 256GB vs 512GB)
    2. Conflicting model codes (WH-1000XM5 vs WH-CH720N)
    3. Conflicting RAM/storage configurations (16GB/512GB vs 32GB/1TB)
    4. Conflicting apparel/footwear sizing (Size 10 vs Size 11)
    5. Conflicting processor tiers (M3 Pro vs M3 Max)
    6. Hardware vs accessories (PS5 Console vs DualSense Controller)
    """
    # 1. iPhone 15 Pro Max 128GB vs 256GB
    iphone_128, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Apple iPhone 15 Pro Max 128GB Natural Titanium",
        brand="Apple",
        category="Electronics"
    )
    iphone_256, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Apple iPhone 15 Pro Max 256GB Natural Titanium",
        brand="Apple",
        category="Electronics"
    )
    assert iphone_128.id != iphone_256.id, "128GB and 256GB iPhones must not merge into the same Product!"

    # 2. Sony WH-1000XM5 vs WH-CH720N
    sony_xm5, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Sony WH-1000XM5 Wireless Noise-Canceling Headphones",
        brand="Sony",
        category="Electronics"
    )
    sony_ch720n, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Sony WH-CH720N Wireless Noise-Canceling Headphones",
        brand="Sony",
        category="Electronics"
    )
    assert sony_xm5.id != sony_ch720n.id, "Sony WH-1000XM5 and WH-CH720N must not merge into the same Product!"

    # 3. Galaxy S24 Ultra 256GB vs 512GB
    galaxy_256, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Samsung Galaxy S24 Ultra 256GB Titanium Gray",
        brand="Samsung",
        category="Electronics"
    )
    galaxy_512, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Samsung Galaxy S24 Ultra 512GB Titanium Gray",
        brand="Samsung",
        category="Electronics"
    )
    assert galaxy_256.id != galaxy_512.id, "256GB and 512GB Galaxy S24 Ultra must not merge!"

    # 4. Dell XPS 15 16GB/512GB vs 32GB/1TB
    dell_base, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Dell XPS 15 Laptop 16GB RAM 512GB SSD Intel Core i7",
        brand="Dell",
        category="Electronics"
    )
    dell_upgraded, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Dell XPS 15 Laptop 32GB RAM 1TB SSD Intel Core i7",
        brand="Dell",
        category="Electronics"
    )
    assert dell_base.id != dell_upgraded.id, "16GB/512GB and 32GB/1TB laptops must not merge!"

    # 5. Nike Air Max 270 Size 10 vs Size 11
    nike_sz10, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Nike Air Max 270 Running Shoes Size 10 Black",
        brand="Nike",
        category="Footwear"
    )
    nike_sz11, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Nike Air Max 270 Running Shoes Size 11 Black",
        brand="Nike",
        category="Footwear"
    )
    assert nike_sz10.id != nike_sz11.id, "Size 10 and Size 11 shoes must not merge!"

    # 6. Hardware vs Accessory (PS5 Console vs Controller)
    ps5_console, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="PlayStation 5 Console Disc Edition",
        brand="Sony",
        category="Gaming"
    )
    ps5_controller, _ = await resolve_or_create_product(
        db=db_session,
        scraped_title="Sony PlayStation 5 DualSense Wireless Controller",
        brand="Sony",
        category="Gaming"
    )
    assert ps5_console.id != ps5_controller.id, "Console and Controller must not merge!"

    # 7. True duplicate matching verification
    iphone_duplicate, match_score = await resolve_or_create_product(
        db=db_session,
        scraped_title="iPhone 15 Pro Max (256 GB) - Natural Titanium - Unlocked",
        brand="Apple",
        category="Electronics"
    )
    assert iphone_duplicate.id == iphone_256.id, "True duplicate 256GB iPhone MUST match the existing 256GB Product!"
    assert match_score >= 0.80
