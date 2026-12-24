"""
Newegg shows a sponsored product, with its own price, in a band above the product title. The owner's real AMD Ryzen page was stored at the sponsored RAM's $279.99
instead of the processor's $389.00 because a page-wide fallback read the first price. These pages are small reconstructions of that layout (no live request).
"""
from app.scraper.stores import get_parser_for_url
from app.scraper.stores.newegg import strip_ad_blocks

URL = "https://www.newegg.com/amd-ryzen-7-7800x3d-ryzen-7-7000-series-raphael-zen-4-socket-am5-desktop-cpu-processor/p/N82E16819113793"
TITLE = "AMD Ryzen 7 7800X3D - Ryzen 7 7000 Series Zen 4 8-Core 4.2 GHz - Socket AM5 120W Desktop Processor"

# New layout: no li.price-current, the price is a plain block after the title; the sponsored band sits above the title.
NEW_LAYOUT = f"""<html><head><title>{TITLE} - Newegg.com</title></head><body>
<div class="top-ad-band"><img alt=""><span class="ad-title">Team Group 16GB (2 x 8GB) 288-Pin PC RAM DDR5 6000 Memory</span><span class="ad-price">$279.99</span><small>Sponsored</small></div>
<h1 class="product-title">{TITLE}</h1>
<div class="buy-panel"><div class="price-box"><span class="big-price">$389<sup>.00</sup></span> <del>$449.00</del></div>
<button>Add to cart</button></div>
<div class="alt-item">An alternative item is available: AMD Ryzen 7 9800X3D <b>$444.00</b></div>
</body></html>"""

# Old layout: the specific selectors work and must keep working.
OLD_LAYOUT = f"""<html><head><title>{TITLE} - Newegg.com</title></head><body>
<div class="item-cell sponsored-band"><a class="item-title">Team Group RAM</a><li class="price-current"><strong>279</strong><sup>.99</sup></li></div>
<div class="product-wrap"><h1 class="product-title">{TITLE}</h1>
<div class="product-pane"><div class="product-buy-box"><li class="price-current"><strong>389</strong><sup>.00</sup></li><span class="price-was">$449.00</span></div></div></div>
</body></html>"""

# Nothing below the title carries a price: the answer is nothing, never the sponsored band's number.
NO_PRICE_BELOW_TITLE = f"""<html><head><title>{TITLE} - Newegg.com</title></head><body>
<div class="top-ad-band"><span class="ad-title">Team Group RAM</span><span class="ad-price">$279.99</span><small>Sponsored</small></div>
<h1 class="product-title">{TITLE}</h1><div class="buy-panel"><button>Notify me</button></div></body></html>"""


def _parse(html):
    return get_parser_for_url(URL).parse(html, URL)


def test_the_sponsored_band_above_the_title_never_becomes_the_price():
    for html in (NEW_LAYOUT, NO_PRICE_BELOW_TITLE):
        result = _parse(html)
        assert result is None or result.price != 279.99


def test_the_new_layout_never_returns_the_band_or_the_alternative_items_price():
    result = _parse(NEW_LAYOUT)
    assert result is None or result.price in (None, 389.0)


def test_the_whole_pipeline_used_by_the_extension_never_stores_the_sponsored_price():
    """The owner's case: the page the browser rendered goes through extract_from_rendered_html, the same path as /extension/ingest."""
    from app.scraper.cascade import ScraperCascade
    cascade = ScraperCascade()
    for html in (NEW_LAYOUT, NO_PRICE_BELOW_TITLE):
        data, _tag = cascade.extract_from_rendered_html(html, URL)
        assert data is None or data.price != 279.99
    data, _tag = cascade.extract_from_rendered_html(OLD_LAYOUT, URL)
    assert data is not None and data.price == 389.0


def test_the_old_layout_still_reads_the_buy_box():
    result = _parse(OLD_LAYOUT)
    assert result is not None and result.price == 389.0


def test_sponsored_and_alternative_item_blocks_are_removed_but_the_buy_panel_stays():
    cleaned = strip_ad_blocks(NEW_LAYOUT)
    assert "279.99" not in cleaned and "444.00" not in cleaned
    assert "389" in cleaned and "Add to cart" in cleaned and TITLE in cleaned


def test_a_price_that_only_exists_in_a_sponsored_block_is_refused_and_one_in_the_buy_panel_is_kept():
    parser = get_parser_for_url(URL)
    assert parser.dom_price_is_in_product_area(NEW_LAYOUT, 279.99) is False
    assert parser.dom_price_is_in_product_area(NEW_LAYOUT, 444.0) is False
    assert parser.dom_price_is_in_product_area(NEW_LAYOUT, 389.0) is True
    assert parser.dom_price_is_in_product_area(NEW_LAYOUT, 12.34) is True     # not written as page text at all: cannot be judged, allowed


REAL_2026 = (__import__("pathlib").Path(__file__).parent / "fixtures" / "html" / "newegg_buybox_2026.html").read_text(encoding="utf-8")


def test_the_real_2026_buy_box_reads_the_checked_buy_new_price_not_another_sellers_offer():
    """Cut verbatim from the page the owner's browser sent (AMD Ryzen 7 7800X3D): Buy Used $328.00, Buy New (checked) $389.00, and lines such as
    "available for $344.99 from a Top Rated seller" / "17 New from $344.99" that belong to other sellers. The stored price was $344.99."""
    data = _parse(REAL_2026)
    assert data is not None and data.price == 389.0 and data.original_price == 449.0
    assert data.winning_selector == "newegg_dom:buybox-checked-pane"


def test_the_real_2026_page_through_the_extension_pipeline_gives_the_buy_new_price():
    from app.scraper.cascade import ScraperCascade
    data, _tag = ScraperCascade().extract_from_rendered_html(REAL_2026, URL)
    assert data is not None and data.price == 389.0
    assert data.condition == "new" and data.stock_status == "in_stock"


def test_selected_used_price_and_sold_out_action_survive_another_sellers_cart():
    from bs4 import BeautifulSoup
    from app.scraper.cascade import ScraperCascade

    soup = BeautifulSoup(REAL_2026, "html.parser")
    for radio in soup.select("input[name='product-buy-condition']"):
        if radio.find_parent("label").get_text(strip=True) == "Buy Used":
            radio["checked"] = ""
        else:
            radio.attrs.pop("checked", None)
    actions = soup.select_one("#ProductBuy")
    actions.clear()
    actions.append("Out of stock")
    other_offer = soup.new_tag("button")
    other_offer.string = "Add to Cart"
    soup.body.append(other_offer)

    html = str(soup)
    direct = _parse(html)
    captured, _ = ScraperCascade().extract_from_rendered_html(html, URL)
    for result in (direct, captured):
        assert (result.price, result.condition, result.stock_status) == (328.0, "used", "out_of_stock")


def test_newegg_preserves_the_selected_structured_offers_currency():
    html = """<h1 class="product-title">AMD Ryzen 7 7800X3D</h1>
        <script type="application/ld+json">{"@type":"Product","name":"AMD Ryzen 7 7800X3D",
        "offers":{"@type":"Offer","price":"299","priceCurrency":"GBP"}}</script>"""
    global_url = "https://www.newegg.com/global/uk-en/p/N82E16819113793"
    result = get_parser_for_url(global_url).parse(html, global_url)
    assert (result.price, result.currency) == (299, "GBP")


def test_a_single_condition_page_without_a_condition_radio_reads_the_buy_box_price():
    """The owner's ASUS Dual RTX 5060 Ti page (recorded 2026-10-19): one buy-box pane, no Buy Used/Buy New radio, the price in div.price-current_2026, an
    empty <span class="price-current"> decoy in the same pane, and a sponsored card at $44.90. The parser returned nothing ("Newegg failed")."""
    import gzip
    html = gzip.open(__import__("pathlib").Path(__file__).parent / "fixtures" / "html" / "newegg_single_condition_2026.html.gz", "rt", encoding="utf-8", errors="ignore").read()
    data = _parse(html)
    assert data is not None and data.price == 799.99
    assert data.winning_selector == "newegg_dom:buybox-checked-pane"
