"""An Amazon page opened with extra address parts is the listing already tracked; a store's own status field beats a stale schema.org InStock."""
import pytest
from sqlalchemy import select

from app.models.product import Product
from app.scraper.base_parser import ScrapedData
from app.scraper.cascade import ScraperCascade
from app.scraper.stock_signals import data_says_unavailable
from app.services.product_ingestion import ProductIngestionService


def _data(title):
    return ScrapedData(title=title, price=24899.0, currency="MXN", in_stock=True, in_stock_known=True, price_source="PAGE_DOM")


@pytest.mark.asyncio
async def test_same_asin_with_extra_query_joins_the_tracked_product(db_session):
    first, l1, _ = await ProductIngestionService.persist_scraped(db_session, "https://www.amazon.com.mx/Xbox-Gaming-Console/dp/B0FLL7CY91", "amazon.com.mx",
                                                                 _data("Xbox Series X 1TB Console with Wireless Controller 4K"), "TEST")
    second, l2, _ = await ProductIngestionService.persist_scraped(db_session, "https://www.amazon.com.mx/Xbox-Gaming-Console-Wireless-Controller/dp/B0FLL7CY91?th=1", "amazon.com.mx",
                                                                  _data("Xbox Series X - Gaming Console - 1TB SSD (2025) - Includes Controller - Carbon Black Edition"), "TEST")
    assert second.id == first.id and l2.id == l1.id
    assert len((await db_session.execute(select(Product))).scalars().all()) == 1


def test_lenovo_status_field_with_zero_inventory_is_unavailable():
    page = '<meta name="inventory" content="0" ><script>{"pmi":{"marketingStatus":"Temporarily Unavailable"}}</script>'
    assert data_says_unavailable(page)
    assert not data_says_unavailable('<meta name="inventory" content="0"><script>{"marketingStatus":null}</script>')
    assert not data_says_unavailable('<script>{"marketingStatus":"Temporarily Unavailable"}</script>')


def test_stale_schema_instock_does_not_win_over_the_status_field():
    html = ('<html><head><meta name="inventory" content="0"><script type="application/ld+json">{"@type":"Product","name":"Xbox Series X Console","offers":{"@type":"Offer",'
            '"price":649.99,"priceCurrency":"USD","availability":"http://schema.org/InStock"}}</script></head><body><h1>Xbox Series X Console</h1>'
            '<script>{"pmi":{"marketingStatus":"Temporarily Unavailable"}}</script></body></html>')
    data, _ = ScraperCascade().extract_from_rendered_html(html, "https://www.lenovo.com/us/en/p/game-consoles/78015889")
    assert data is not None and data.price == 649.99 and data.in_stock is False


def test_newegg_front_box_leads_the_gallery_not_the_specs_card():
    from app.services.image_resolver import clean_gallery
    base = "https://c1.neweggimages.com/productimage/nb640/19-113-793-"
    out = clean_gallery([base + "01.jpg", base + "02.png", base + "03.png", base + "04.png"])
    assert out[0].endswith("-02.png") and out[-1].endswith("-01.jpg")


@pytest.mark.asyncio
async def test_reading_a_tracked_address_with_another_title_does_not_make_a_new_product(db_session):
    url = "https://www.conrad.de/de/p/amd-ryzen-7-7800x3d-2851324.html"
    first, l1, _ = await ProductIngestionService.persist_scraped(db_session, url, "conrad.de", _data("AMD Ryzen 7 7800X3D 8 Core Desktop Processor"), "TEST")
    second, l2, _ = await ProductIngestionService.persist_scraped(db_session, url, "conrad.de", _data("AMD Ryzen 7 7800X3D 8 x 4.2 GHz Octa Core Prozessor (CPU) WOF Sockel (PC)"), "TEST")
    assert second.id == first.id and l2.id == l1.id
    assert len((await db_session.execute(select(Product))).scalars().all()) == 1


def test_store_security_seals_are_not_product_pictures():
    from app.services.image_resolver import is_valid_product_image_url
    assert not is_valid_product_image_url("https://www.buydig.com/Assets/Images/seal-bbb.gif")
    assert is_valid_product_image_url("https://www.buydig.com/shop/product-image.aspx?size=500&picId=1044832")


def test_socks_are_apparel_not_appliances():
    from app.services.product_identity import infer_category_and_brand
    assert infer_category_and_brand("All Gender Crew Run Sock 3-Pack")[0] == "Apparel"
    assert infer_category_and_brand("Acer Aspire 16 AI OLED Laptop")[0] == "Computers"


def test_see_all_buying_options_is_not_out_of_stock():
    from app.scraper.stores import get_parser_for_url
    html = ('<html><body><span id="productTitle">ASUS Dual GeForce RTX 5060 Ti 16GB Graphics Card</span><span id="glow-ingress-line2">New York 10002</span>'
            '<div id="outOfStockBuyBox_feature_div"><span>High price</span><span id="buybox-see-all-buying-choices"><a>See All Buying Options</a></span></div></body></html>')
    for url in ("https://www.amazon.com/dp/B0F7WB6LSH", "https://www.amazon.de/dp/B0F7WB6LSH"):
        d = get_parser_for_url(url).parse(html, url)
        assert d.price is None and d.in_stock_known is False and d.availability_detail == "no_featured_offer"


def test_stock_is_read_from_the_page_in_the_shops_own_language():
    from app.scraper.stock_signals import infer_stock_from_page as seen
    pad = "<p>" + "x" * 600 + "</p>"
    assert seen("<html><body>" + pad + '<button id="add-to-cart-button">Kaufen</button></body></html>') is True
    assert seen("<html><body>" + pad + "<button>In den Warenkorb</button></body></html>") is True
    assert seen("<html><body>" + pad + "<div>Derzeit nicht verfügbar.</div></body></html>") is False
    assert seen("<html><body>" + pad + "<div>Derzeit nicht verfügbar.</div><button>In den Warenkorb</button></body></html>") is None
    assert seen("<html><body>" + pad + "</body></html>") is None


def test_a_store_page_not_found_is_recognised_but_a_product_page_is_not():
    from app.api.extension import _page_is_gone
    assert _page_is_gone("<html><head><title>404 - Page Not Found | Currys</title></head><body>Sorry</body></html>")
    assert not _page_is_gone('<html><head><title>Product 404 Cable</title></head><body><script type="application/ld+json">{"@type":"Product"}</script></body></html>')
    assert not _page_is_gone("<html><head><title>ASUS Dual RTX 5060 Ti | Currys</title></head><body></body></html>")


_SIZED = ('<html><head><script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"productTemplate":{"newSizes":['
          '{"size":{"display":"4.5"},"lowestPriceOption":{"price":{"value":9400},"isAvailable":true}},'
          '{"size":{"display":"9"},"lowestPriceOption":{"price":{"value":18000},"isAvailable":true}},'
          '{"size":{"display":"9.5"},"lowestPriceOption":{"price":{"value":15000},"isAvailable":false}}]}}}}</script></head><body></body></html>')


def test_per_size_prices_are_read_from_the_pages_own_data():
    from app.services.size_prices import read_size_prices
    sp = read_size_prices(_SIZED)
    assert sp["4.5"]["price"] == 94.0 and sp["9"]["price"] == 180.0 and sp["9"]["available"] is True
    assert sp["9.5"]["available"] is False
    assert read_size_prices("<html><body>size</body></html>") == {}


@pytest.mark.asyncio
async def test_a_listing_pinned_to_size_9_takes_the_size_9_price_not_the_pages_default(db_session):
    from app.services import variant_pin
    url = "https://www.flightclub.com/golf-le-fleur-x-gianno-low-evergreen-169841c"
    d = ScrapedData(title="Golf Le Fleur x Gianno Low Evergreen", price=94.0, currency="USD", in_stock=True, in_stock_known=True, price_source="PAGE_DOM")
    d.selected_size = "4.5"
    _p, listing, _ = await ProductIngestionService.persist_scraped(db_session, url, "flightclub.com", d, "TEST")
    listing.variants_json = variant_pin.set_pinned_size(listing.variants_json, "9")
    await db_session.commit()
    d2 = ScrapedData(title="Golf Le Fleur x Gianno Low Evergreen", price=94.0, currency="USD", in_stock=True, in_stock_known=True, price_source="PAGE_DOM")
    object.__setattr__(d2, "size_prices", __import__("app.services.size_prices", fromlist=["x"]).read_size_prices(_SIZED))
    _p, listing, _ = await ProductIngestionService.persist_scraped(db_session, url, "flightclub.com", d2, "TEST")
    assert listing.current_price == 180.0


@pytest.mark.asyncio
async def test_a_silent_read_never_erases_a_known_out_of_stock(db_session):
    url = "https://www.amazon.com.au/dp/B0F7WB6LSH"
    unavailable = ScrapedData(title="ASUS Dual GeForce RTX 5060 Ti 16GB", price=1553.21, currency="AUD", in_stock=False, in_stock_known=True, price_source="PAGE_DOM")
    _, listing, _ = await ProductIngestionService.persist_scraped(db_session, url, "amazon.com.au", unavailable, "BROWSER_EXTENSION")
    assert listing.stock_status == "out_of_stock"
    silent = ScrapedData(title="ASUS Dual GeForce RTX 5060 Ti 16GB", price=1553.21, currency="AUD", in_stock=True, in_stock_known=False, price_source="SEARCH_CARD")
    _, listing, _ = await ProductIngestionService.persist_scraped(db_session, url, "amazon.com.au", silent, "L0_AMAZON_COM_AU")
    assert listing.stock_status == "out_of_stock"      # a search card that states no stock is not a restock
