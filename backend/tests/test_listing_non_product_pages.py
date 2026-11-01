"""Pages found priced although they are not products (second-reader check, 2026-11-01), and real product addresses that must stay products."""
import pytest

from app.scraper.trust import is_listing_url


@pytest.mark.parametrize("url", [
    "https://direct.playstation.com/en-us/trade-in-and-trade-up",
    "https://www.xxxlutz.de/esstische-holz-C70C2C1?pa_solid_wood=massiv",
    "https://lavamobiles.com/press-and-media",
    "https://www.toolstation.com/branches/aberdeen-bridge-of-don",
    "https://www.ulta.com/beautyservices/hair-salon/hair-color-services",
    "https://www.urbanladder.com/sections/dining-table-set",
])
def test_non_product_pages_are_listing_like(url):
    assert is_listing_url(url) is True


@pytest.mark.parametrize("url", [
    "https://www.amazon.com/dp/B0F7WB6LSH",
    "https://www.pbteen.com/products/gear-up-splatter-backpack-water-bottle-bundle/",
    "https://www.example-shop.com/products/winter-jacket?attribute_pa_color=red",
    "https://www.nike.com/t/air-max-90-mens-shoes-6n7J4f/CN8490-002",
    "https://www.bestbuy.com/site/apple-airpods-pro/6447382.p?skuId=6447382",
])
def test_real_product_addresses_stay_products(url):
    assert is_listing_url(url) is False


@pytest.mark.parametrize("url", [
    "https://shop.example.com/product/oak-dining-table/?pa_size=m",
    "https://shop.example.com/sections/electronics/laptops-123456/",
])
def test_a_product_marker_or_id_beats_the_section_and_filter_rules(url):
    assert is_listing_url(url) is False
