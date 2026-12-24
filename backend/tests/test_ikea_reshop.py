from urllib.parse import quote

from app.scraper.cascade import ScraperCascade
from app.services.coverage_queue import clean_queue_url
from app.services import search_filters, store_archive
from app.services.store_registry import clean_canonical_product_url, is_genuine_product_pdp_url


URL = "https://www.ikea.com/gb/en/second-hand/buy-from-ikea/#/wembley+london/885881457"


def offer(document_url=URL, availability="Available in IKEA Wembley - London"):
    return f'''<html><body><article aria-label="Product details">
      <div class="price-module"><h2>TUFFING loft bed frame</h2>
        <span class="price-module__comparison-price"><span class="price__sr-text">Previous price £ 129</span></span>
        <span class="price-module__current-price"><span class="price__sr-text">£ 80</span></span>
      </div>
      <ul><li><strong class="list-view-item__title">{availability}</strong></li>
        <li><strong class="list-view-item__title">Product Condition</strong>
          <span class="list-view-item__description">Good</span></li></ul>
      <a href="/gb/en/profile/login?from={quote(document_url + '/reservation-summary', safe='')}">Log in to reserve</a>
    </article></body></html>'''


def test_branch_offer_keeps_its_address_current_price_and_pickup_location():
    assert clean_canonical_product_url(URL.replace("#", "?utm_source=test#")) == URL
    assert clean_queue_url(URL) == URL
    assert is_genuine_product_pdp_url(URL)
    assert not is_genuine_product_pdp_url(URL.rsplit("/", 1)[0])
    for key in (search_filters.canonical_url, store_archive.canonical_url):
        assert key(URL) != key(URL.replace("1457", "1000"))
    data, _ = ScraperCascade().extract_from_rendered_html(offer(), URL)
    assert (data.price, data.original_price, data.currency) == (80, 129, "GBP")
    assert data.stock_status == "in_stock"
    assert data.location_used == "IKEA Wembley - London"
    assert data.availability_detail == "available_for_pickup"
    assert data.condition_grade == "good"
    assert data.ships_to_location is None


def test_stale_item_and_unstated_availability():
    reader = ScraperCascade().extract_from_rendered_html
    assert reader(offer(), URL.replace("1457", "1000"))[0] is None
    assert reader(offer(availability="Select a store"), URL)[0].stock_status == "unknown"
    assert reader(offer(availability="Available in IKEA Wembley - London").replace(
        '<strong class="list-view-item__title">Available', '<strong hidden class="list-view-item__title">Available'
    ), URL)[0].stock_status == "unknown"
