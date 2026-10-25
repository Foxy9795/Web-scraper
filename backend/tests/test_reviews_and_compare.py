import pytest
from httpx import AsyncClient
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.review import Review
from app.models.enums import DataSource, StoreTier, CountryCode
from app.scraper.reviews.review_scraper import extract_reviews_from_html
from app.scraper.search_scrapers import calculate_title_similarity


def test_review_scraper_html_extraction():
    # Test Amazon review HTML structure
    amazon_review_html = """
    <html>
      <body>
        <div data-hook="review">
          <span class="a-profile-name">Alex Johnson</span>
          <i data-hook="review-star-rating" class="a-icon-star"><span class="a-icon-alt">5.0 out of 5 stars</span></i>
          <a data-hook="review-title"><span>Exceptional sound quality!</span></a>
          <span data-hook="review-body"><span>These are hands down the best noise-cancelling headphones I have ever used.</span></span>
          <span data-hook="review-date">Reviewed in the United States on August 12, 2026</span>
        </div>
      </body>
    </html>
    """
    reviews = extract_reviews_from_html(amazon_review_html, domain="amazon.com")
    assert len(reviews) == 1
    assert reviews[0]["author"] == "Alex Johnson"
    assert reviews[0]["rating"] == 5.0
    assert reviews[0]["title"] == "Exceptional sound quality!"
    assert "best noise-cancelling" in reviews[0]["body"]
    assert reviews[0]["verified_purchase"] is True


def test_title_similarity_matching():
    # High similarity
    sim1 = calculate_title_similarity(
        "Nike Men's Vomero 18 Running Shoes - Black/White",
        "Nike Vomero 18 Road Running Shoes Black White"
    )
    assert sim1 > 0.5

    # Low similarity (different products)
    sim2 = calculate_title_similarity(
        "Apple iPhone 15 Pro Max 256GB Natural Titanium",
        "Sony WH-1000XM5 Wireless Headphones"
    )
    assert sim2 < 0.1


@pytest.mark.asyncio
async def test_reviews_api_and_storage(client: AsyncClient, test_db):
    store = Store(name="AudioDepot", domain="audiodepot.com", slug="audiodepot", country=CountryCode.US, tier=StoreTier.TIER_B)
    product = Product(title="Studio Monitor Headphones", canonical_slug="studio-monitor-headphones", category="Audio")
    test_db.add_all([store, product])
    await test_db.commit()
    await test_db.refresh(store)
    await test_db.refresh(product)

    listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url="https://audiodepot.com/headphones",
        current_price=149.99,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    test_db.add(listing)
    await test_db.commit()
    await test_db.refresh(listing)

    # Insert a real customer review row into the Review table
    review = Review(
        store_product_id=listing.id,
        author="Sarah M.",
        rating=4.8,
        title="Crisp highs and punchy bass",
        body="Used these for 3 weeks in the recording studio. Build quality is stellar.",
        verified_purchase=True
    )
    test_db.add(review)
    await test_db.commit()

    # Query reviews API
    resp = await client.get(f"/api/v1/reviews/product/{product.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_reviews"] == 1
    assert data["reviews"][0]["author"] == "Sarah M."
    assert data["reviews"][0]["rating"] == 4.8
    assert "Crisp highs" in data["reviews"][0]["title"]


@pytest.mark.asyncio
async def test_compare_api_multi_store(client: AsyncClient, test_db):
    store_a = Store(name="Store A", domain="storea.com", slug="store-a", country=CountryCode.US)
    store_b = Store(name="Store B", domain="storeb.com", slug="store-b", country=CountryCode.US)
    prod_1 = Product(title="Laptop X", canonical_slug="laptop-x", category="Computers")
    prod_2 = Product(title="Laptop Y", canonical_slug="laptop-y", category="Computers")
    test_db.add_all([store_a, store_b, prod_1, prod_2])
    await test_db.commit()
    await test_db.refresh(store_a)
    await test_db.refresh(store_b)
    await test_db.refresh(prod_1)
    await test_db.refresh(prod_2)

    l1 = StoreProduct(product_id=prod_1.id, store_id=store_a.id, url="https://storea.com/lx", current_price=999.0, currency="USD", data_source=DataSource.SCRAPED_LIVE)
    l2 = StoreProduct(product_id=prod_2.id, store_id=store_b.id, url="https://storeb.com/ly", current_price=1099.0, currency="USD", data_source=DataSource.SCRAPED_LIVE)
    test_db.add_all([l1, l2])
    await test_db.commit()

    resp = await client.get(f"/api/v1/compare/?ids={prod_1.id},{prod_2.id}&currency=USD")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["comparison"]) == 2
    assert data["comparison"][0]["best_price"] == 999.0
    assert data["comparison"][1]["best_price"] == 1099.0


@pytest.mark.asyncio
async def test_compare_discover_endpoint(client: AsyncClient, monkeypatch):
    async def fake_discover(query, min_similarity=0.35):
        return [{"title": "Nike Air Vomero", "price": 120.0, "currency": "USD", "domain": "nike.com"}]
    from app.api import compare
    monkeypatch.setattr(compare, "discover_cross_store_listings", fake_discover)
    resp = await client.get("/api/v1/compare/discover?q=Nike+Vomero&currency=USD")
    assert resp.status_code == 200
    data = resp.json()
    assert "query" in data
    assert "results" in data
    assert data["query"] == "Nike Vomero"
    assert isinstance(data["results"], list)
