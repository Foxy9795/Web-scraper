from app.scraper.trust import is_listing_url


def test_alternate_category_pages_are_listings_and_product_pages_are_not():
    assert is_listing_url("https://www.alternate.de/Apple/iPhone-17-Pro")
    assert not is_listing_url("https://www.alternate.de/Apple/iPhone-17-Pro-256-GB-Smartphone/html/product/1234567")
    assert not is_listing_url("https://www.alternate.de/product/1234567")
