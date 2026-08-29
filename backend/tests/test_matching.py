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
