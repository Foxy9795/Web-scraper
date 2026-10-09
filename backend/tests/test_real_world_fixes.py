"""Regressions found by running the scraper against live stores (Shopify minor units, error pages, <title>-only pages)."""
import asyncio

from app.scraper.cascade import ScraperCascade
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.stores import get_parser_for_url

SHOPIFY_VARIANTS = (
    '<html><head><title>Terry Bucket Hat | Brooklinen</title></head><body><h1>Terry Bucket Hat</h1>'
    '<script>var meta={"product":{"variants":[{"id":1,"price":2940,"name":"Terry Bucket Hat - Melon","public_title":"Melon","sku":"H1"}]}};</script>'
    '</body></html>'
)
TITLE_ONLY_OG_PRICE = (
    '<html><head><title>Mixed Berry Black Edition Ready-to-Drink 4-Pack &ndash; Huel</title>'
    '<meta property="og:title" content=""><meta property="og:price:amount" content="25.00">'
    '<meta property="og:price:currency" content="USD"></head><body><p>x</p></body></html>'
)


def _parse(html, url):
    return get_parser_for_url(url).parse(html, url)


def test_shopify_variant_integer_price_is_minor_units():
    data = _parse(SHOPIFY_VARIANTS, "https://www.example-shop.com/products/terry-bucket-hat")
    assert data.price == 29.4


def test_quoted_decimal_price_in_variant_json_is_not_divided():
    html = SHOPIFY_VARIANTS.replace('"price":2940', '"price":"29.40"')
    assert _parse(html, "https://www.example-shop.com/products/terry-bucket-hat").price == 29.4


def test_integer_price_without_shopify_markers_is_a_plain_amount():
    html = '<html><head><title>Laptop Pro 14</title></head><body><h1>Laptop Pro 14</h1><script>var d={"name":"Laptop Pro 14","price":1249,"sku":"L1"};</script></body></html>'
    assert _parse(html, "https://www.example-electronics.com/p/laptop-pro-14").price == 1249


def test_price_arbiter_does_not_undo_minor_unit_division():
    assert UniversalPriceSanitizer.parse_numeric_price("199900", currency="INR", domain="shop.in", source_type="shopify_variant") == 1999.0


def test_title_tag_fallback_strips_brand_suffix():
    data = _parse(TITLE_ONLY_OG_PRICE, "https://www.example-nutrition.com/products/mixed-berry")
    assert data.title == "Mixed Berry Black Edition Ready-to-Drink 4-Pack"
    assert data.price == 25.0


def test_error_page_body_is_never_extracted(monkeypatch):
    """A 404 whose body still contains a priced product (a stale template or a search block) must not produce a price."""
    cascade = ScraperCascade()
    url = "https://www.example-shop.com/products/terry-bucket-hat"

    async def fake_l1(self, u, proxy):
        return None, 404

    async def fake_l2(self, u, proxy):
        return SHOPIFY_VARIANTS, 404

    monkeypatch.setattr(ScraperCascade, "_layer_1_httpx", fake_l1)
    monkeypatch.setattr(ScraperCascade, "_layer_2_curl_cffi", fake_l2)
    html, layer = asyncio.run(cascade.fetch_html(url))
    assert html is None and layer == "FAILED"


def _ld_page(availability):
    avail = f',"availability":"https://schema.org/{availability}"' if availability else ""
    return (
        '<html><head><title>Galaxy Phone 128 GB | ExampleMart</title>'
        '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Galaxy Phone 128 GB Cream",'
        '"image":"https://img.example-mart.com/p.jpg","sku":"G128","offers":{"@type":"Offer","price":76999,"priceCurrency":"INR"' + avail + '}}</script></head>'
        '<body><h1>Galaxy Phone 128 GB Cream</h1><div class="swatch">256 GB &mdash; Out of stock</div><p>Related: Sold out</p></body></html>'
    )


def _extract(html):
    url = "https://www.example-mart.com/p/galaxy-phone-128gb"
    data, _tag = ScraperCascade()._extract_product_from_html(html, url, "example-mart.com", get_parser_for_url(url), "L2_CURL_CFFI")
    return data


def test_explicit_in_stock_is_not_overridden_by_other_variants_text():
    data = _extract(_ld_page("InStock"))
    assert data is not None and data.in_stock is True and data.in_stock_known is True


def test_page_text_still_marks_out_of_stock_when_markup_states_no_availability():
    data = _extract(_ld_page(None))
    assert data is not None and data.in_stock is False


def test_explicit_out_of_stock_is_kept():
    data = _extract(_ld_page("OutOfStock"))
    assert data is not None and data.in_stock is False and data.in_stock_known is True


def _store_page(body):
    return ('<html><head><title>Mini Lipstick Duo - Example Cosmetics</title><meta property="og:title" content="Mini Lipstick Duo">'
            '<meta property="og:price:amount" content="20.00"><meta property="og:price:currency" content="USD"></head><body>' + body + "</body></html>")


def test_hidden_notify_me_template_does_not_mark_a_purchasable_product_sold_out():
    html = _store_page('<h1>Mini Lipstick Duo</h1><button>ADD TO CART</button>'
                       '<div class="hidden"><p>This product is currently unavailable. Sign up below to be notified.</p></div>'
                       '<div style="display:none">Item currently sold out</div>')
    url = "https://www.example-cosmetics.com/products/mini-lipstick-duo"
    data = get_parser_for_url(url).parse(html, url)
    assert data.in_stock is True and data.price == 20.0


def test_visible_sold_out_notice_without_add_to_cart_is_out_of_stock():
    html = _store_page('<h1>Mini Lipstick Duo</h1><p>This product is currently unavailable. Sign up below to be notified.</p><button disabled>Add to cart</button>')
    url = "https://www.example-cosmetics.com/products/mini-lipstick-duo"
    assert get_parser_for_url(url).parse(html, url).in_stock is False


def test_visible_phrase_with_an_active_add_to_cart_is_not_enough():
    from app.scraper.stock_signals import page_says_unavailable
    from bs4 import BeautifulSoup
    soup = BeautifulSoup('<h1>Duo</h1><p>Related: Sold out</p><button>Add to Cart</button>', "lxml")
    assert page_says_unavailable(soup, ["sold out"]) is False


def test_restored_and_h1_condition_are_detected():
    from app.scraper.offer_details import condition_from_text, details_from_html
    assert condition_from_text("Restored Apple AirPods Pro 2, White") == "refurbished"
    assert condition_from_text("Restored: Like New") == "refurbished"
    html = "<html><body><h1>Pre-Owned Apple AirPods Pro 2 with USB-C Case</h1><div class='product-info'>Sold by Rapid Tech</div></body></html>"
    assert details_from_html(html, "USD", "example-store.com", "Apple AirPods Pro 2 - Example Store")["condition"] == "used"


def test_list_price_is_read_from_meta_and_structured_markup():
    from app.scraper.list_price import list_price_from_markup
    meta = '<html><head><meta property="product:original_price:amount" content="734.00"></head></html>'
    assert list_price_from_markup(meta, 551.0, "INR") == 734.0
    ld = ('<html><head><script type="application/ld+json">{"offers":{"price":551,"priceSpecification":['
          '{"price":551.0},{"priceType":"https://schema.org/StrikethroughPrice","price":734.0}]}}</script></head></html>')
    assert list_price_from_markup(ld, 551.0, "INR") == 734.0


def test_list_price_never_lower_or_absurd():
    from app.scraper.list_price import list_price_from_markup
    low = '<html><head><meta property="product:original_price:amount" content="400.00"></head></html>'
    absurd = '<html><head><meta property="product:original_price:amount" content="90000.00"></head></html>'
    assert list_price_from_markup(low, 551.0, "INR") is None
    assert list_price_from_markup(absurd, 551.0, "INR") is None


def test_cascade_carries_stated_list_price():
    html = ('<html><head><title>Rice Water Combo | Shop</title><meta property="og:price:amount" content="551.00">'
            '<meta property="product:original_price:amount" content="734.00"><meta property="og:price:currency" content="INR">'
            '<script type="application/ld+json">{"@type":"Product","name":"Rice Water Cleanse Combo","offers":{"price":551,"priceCurrency":"INR",'
            '"availability":"https://schema.org/InStock"}}</script></head><body><h1>Rice Water Cleanse Combo</h1></body></html>')
    url = "https://www.example-beauty.in/products/rice-water-combo"
    data, _ = ScraperCascade()._extract_product_from_html(html, url, "example-beauty.in", get_parser_for_url(url), "L2_CURL_CFFI")
    assert data.price == 551.0 and data.original_price == 734.0


def test_asset_urls_are_not_scraped():
    url = "https://www.example-shoes.com/static/fonts/DIN-Regular.woff2"
    data, layer = asyncio.run(ScraperCascade().scrape(url))
    assert data is None and layer == "FAILED"


def test_pdp_validator_needs_positive_evidence():
    from app.services.store_registry import is_genuine_product_pdp_url as ok
    for bad in ("https://x.com/images/favicon.ico", "https://www.hoka.com/en/us/", "https://stockx.com/brands",
                "https://www.sierra.com/lp2/about-us/", "https://x.com/collections/mens", "https://www.jdsports.com/plp/nike-club-fleece"):
        assert not ok(bad), bad
    for good in ("https://www.patagonia.com/product/lightweight-beach-towel/20031.html", "https://www.newbalance.com/pd/brighton-v2/MG202.html",
                 "https://x.com/products/blue-shirt", "https://x.com/collections/mens/products/blue-shirt", "https://www.academy.com/p/meta-glasses"):
        assert ok(good), good


def test_error_page_titles_are_generic():
    from app.scraper.trust import is_generic_title
    for t in ("Site Unavailable", "503 Service Unavailable", "Something went wrong", "Pardon Our Interruption", "Internal Server Error"):
        assert is_generic_title(t, "dickssportinggoods.com"), t
    assert not is_generic_title("Nike Air Zoom Pegasus 41 Men's Road Running Shoes", "dickssportinggoods.com")


def test_platform_currency_corrects_a_hardcoded_markup_label():
    from app.scraper.platform_currency import platform_currency_for_price
    html = '{"productVariants":[{"price":{"amount":5500.0,"currencyCode":"INR"}}]}'
    assert platform_currency_for_price(html, 5500.0) == "INR"
    assert platform_currency_for_price(html, 41.0) is None          # unrelated amount: never relabel
    mixed = '{"price":{"amount":10.0,"currencyCode":"USD"}} {"price":{"amount":10.0,"currencyCode":"INR"}}'
    assert platform_currency_for_price(mixed, 10.0) is None         # ambiguous: leave the label alone


def test_cascade_relabels_currency_from_platform_analytics():
    html = ('<html><head><title>Bucket Hat | Shop</title><script type="application/ld+json">{"@type":"Product","name":"Fenty Bucket Hat",'
            '"image":"https://img.example-shop.com/h.jpg","offers":{"@type":"Offer","price":"5500.0","priceCurrency":"USD",'
            '"availability":"https://schema.org/InStock"}}</script>'
            '<script>var a={"productVariants":[{"price":{"amount":5500.0,"currencyCode":"INR"}}]};</script></head><body><h1>Fenty Bucket Hat</h1></body></html>')
    url = "https://www.example-shop.com/en-in/products/fenty-bucket-hat"
    data, _ = ScraperCascade()._extract_product_from_html(html, url, "example-shop.com", get_parser_for_url(url), "L2_CURL_CFFI")
    assert data.price == 5500.0 and data.currency == "INR"


def test_listing_pages_are_rejected_but_products_are_not():
    from app.scraper.trust import is_listing_url
    for listing in ("https://www.birchlane.com/wall-decor-mirrors/cat/wall-decor-c1870917.html",
                    "https://www.allmodern.com/bedding/cat/bedding-c29047.html", "https://www.jdsports.com/plp/nike-club-fleece"):
        assert is_listing_url(listing), listing
    for product in ("https://www.birchlane.com/wall-decor-mirrors/pdp/arched-mirror-w001234567.html", "https://x.com/products/blue-shirt",
                    "https://x.com/category/blue-shirt-1234567", "https://www.newbalance.com/pd/brighton-v2/MG202.html",
                    "https://www.example.com/men/shirts/blue-linen-shirt/prod12345"):
        assert not is_listing_url(product), product


def test_cascade_does_not_return_a_price_for_a_category_page():
    html = ('<html><head><title>Bedding Essentials | Shop</title><script type="application/ld+json">{"@type":"Product","name":"Linen Duvet Cover Set",'
            '"offers":{"price":58,"priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head><body><h1>Bedding Essentials</h1></body></html>')
    url = "https://www.jossandmain.com/bedding/cat/bedding-essentials-c1875410.html"
    data, _ = ScraperCascade()._extract_product_from_html(html, url, "jossandmain.com", get_parser_for_url(url), "L2_CURL_CFFI")
    assert data is None


def test_product_evidence_detection():
    from app.scraper.page_type import has_product_evidence
    assert has_product_evidence('<script type="application/ld+json">{"@type":"Product","name":"x"}</script>')
    assert has_product_evidence('<meta property="og:type" content="product">')
    assert has_product_evidence('<span itemprop="price" content="9.99">')
    assert has_product_evidence('<button>Add to cart</button>')
    assert not has_product_evidence('<html><body><h1>App Terms and Conditions</h1><p>Plans from $1,999.00 per year.</p></body></html>')
    assert not has_product_evidence('<html><body><article><h1>What happens after stopping GLP-1</h1><p>Costs ₹1,745 per month.</p></article></body></html>')


def test_dom_price_on_a_terms_page_is_not_a_product():
    html = ('<html><head><title>App Terms and Conditions | Eight Sleep</title></head><body><h1>App Terms and Conditions</h1>'
            '<div class="price">Pod subscription $1,999.00</div><p>These terms apply to the app.</p></body></html>')
    url = "https://www.example-sleep.com/app-terms-conditions-for-the-pod"
    data, _ = ScraperCascade()._extract_product_from_html(html, url, "example-sleep.com", get_parser_for_url(url), "L2_CURL_CFFI")
    assert data is None


def test_currency_is_inferred_from_country_domains_not_silently_usd():
    from app.services.currency import infer_currency_from_domain_or_text as infer
    expected = {"amazon.sa": "SAR", "www.amazon.ae": "AED", "uae.sharafdg.com": "AED", "in.puma.com": "INR", "shop.example.com.br": "BRL",
                "www.takealot.co.za": "ZAR", "www.zalando.pl": "PLN", "www.example.ch": "CHF", "www.example.se": "SEK",
                "www.amazon.com": "USD", "www.bestbuy.com": "USD", "www.example.io": "USD", "www.walmart.com": "USD"}
    for domain, cur in expected.items():
        assert infer(domain) == cur, domain


def test_popup_container_class_is_not_a_buy_button_but_a_real_button_is():
    from app.scraper.page_type import has_product_evidence
    assert not has_product_evidence('<html><body><div class="newaddtoCartPopup"></div><p>Labor Day sale from $500</p></body></html>')
    assert has_product_evidence('<html><body><button class="btn btn-add-to-cart">Reserve</button></body></html>')


def test_help_pages_are_not_product_urls():
    from app.services.store_registry import is_genuine_product_pdp_url as ok
    assert not ok("https://www.asos.com/customer-care/engagement/how-do-i-know-im-talking-to-asos/")
    assert ok("https://www.asos.com/us/nike/nike-air-max-90-sneakers-in-white/prd/204781962")


def test_amazon_storefronts_outside_the_language_map_are_not_usd():
    from app.services.currency import infer_currency_from_domain_or_text as infer
    assert infer("amazon.sa") == "SAR" and infer("amazon.ae") == "AED" and infer("amazon.se") == "SEK"


def test_collection_markup_without_a_product_is_not_a_product_page():
    from app.scraper.page_type import declares_non_product_page
    landing = '<script type="application/ld+json">{"@type":"CollectionPage","name":"Sneaker Steals"}</script><script type="application/ld+json">{"@type":"ItemList","itemListElement":[]}</script>'
    pdp = landing + '<script type="application/ld+json">{"@type":"Product","name":"Tori Pixie"}</script>'
    assert declares_non_product_page(landing)
    assert not declares_non_product_page(pdp)
    assert not declares_non_product_page('<script type="application/ld+json">{"@type":"BreadcrumbList"}</script>')


def test_cascade_rejects_a_collection_landing_page_with_a_price():
    html = ('<html><head><title>SNEAKER STEALS | PUMA India</title><script type="application/ld+json">{"@type":"CollectionPage","name":"Sneaker Steals"}</script>'
            '<meta property="og:price:amount" content="3179.00"><meta property="og:price:currency" content="INR"></head><body><h1>Sneaker Steals</h1>'
            '<button>Add to cart</button></body></html>')
    url = "https://in.example-sport.com/in/en/bls/bls-asset-fav1"
    data, _ = ScraperCascade()._extract_product_from_html(html, url, "in.example-sport.com", get_parser_for_url(url), "L1_HTTPX")
    assert data is None


def test_item_list_of_several_products_is_a_listing_but_a_single_wrapped_product_is_not():
    from app.scraper.jsonld_extractor import extract_schema_jsonld

    def page(n):
        items = ",".join('{"@type":"Product","name":"Shoe %d","offers":{"price":"%d.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}' % (i, 50 + i) for i in range(n))
        return '<script type="application/ld+json">{"@type":"ItemList","itemListElement":[%s]}</script>' % items
    assert extract_schema_jsonld(page(3), "https://x.com/shoes") is None
    assert extract_schema_jsonld(page(1), "https://x.com/shoe-1-p").price == 50.0


def test_embedded_platform_product_data_counts_as_product_evidence():
    from app.scraper.page_type import has_product_evidence
    assert has_product_evidence('<script>var meta={"product":{"variants":[{"id":4623,"price":7800,"public_title":"XS"}]}};</script>')
    assert not has_product_evidence('<script>var nav={"variants":["a","b"]};</script><p>Plans from $9</p>')


def test_collection_page_whose_item_list_holds_products_is_still_a_listing():
    from app.scraper.page_type import declares_non_product_page
    puma = ('<script type="application/ld+json">{"@type":"CollectionPage","name":"Sneaker Steals"}</script>'
            '<script type="application/ld+json">{"@type":"ItemList","itemListElement":[{"@type":"ListItem","item":{"@type":"Product","name":"Tori Pixie"}}]}</script>')
    assert declares_non_product_page(puma)
    graph_pdp = '<script type="application/ld+json">{"@graph":[{"@type":"WebPage"},{"@type":"Product","name":"Tori Pixie"}]}</script>'
    assert not declares_non_product_page(graph_pdp)


def test_campaign_pages_are_listings_but_products_with_those_words_in_the_middle_are_not():
    from app.scraper.trust import is_listing_url
    for promo in ("https://us-store.msi.com/2026-Gaming-PC-Offer", "https://amerisleep.com/labor-day-mattress-sale/", "https://x.com/black-friday", "https://x.com/summer-deals"):
        assert is_listing_url(promo), promo
    for product in ("https://x.com/products/sale-price-tag-gun", "https://www.example.com/p/clearance-rack-hanger/1234567", "https://x.com/dp/B0ABCDEFGH",
                    "https://x.com/offer-letter-template-pro"):
        assert not is_listing_url(product), product


def test_a_product_with_malformed_json_ld_next_to_an_faq_is_still_a_product_page():
    from app.scraper.page_type import declares_non_product_page
    # Kurlon: the Product block has a trailing comma (only the lenient extractor can read it) and the page also carries an FAQPage block.
    kurlon = ('<script type="application/ld+json">{"@type":"Product","name":"Snow Fiber Pillow","offers":{"price":"539","priceCurrency":"INR"},}</script>'
              '<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[]}</script>')
    assert not declares_non_product_page(kurlon)
    # but an article/FAQ page with no Product anywhere is still not a product page
    assert declares_non_product_page('<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[]}</script>')


def test_policy_campaign_and_editorial_urls_are_not_products_but_products_with_markers_are():
    from app.services.store_registry import is_genuine_product_pdp_url as ok
    for bad in ("https://www.beyoung.in/return-refund-and-cancellation", "https://www.poorvika.com/csr-and-whistle-blower-policy",
                "https://www.zalando.it/zalando-informativa-sulla-privacy/", "https://www.apollopharmacy.in/blogs/article/what-happens-after-stopping-glp-1-medications",
                "https://www.lidl.de/c/datenschutz/s10007528", "https://www.emag.ro/label-campaign/oferta-zilei-beauty-2-octombrie", "https://vans.com/en-us/c/new-arrivals-5250",
                "https://www.dell.com/di/v3/fp/session/logout/2c742395-6cc1-4e68-ba00-fdceae72418b"):
        assert not ok(bad), bad
    for good in ("https://www.mochishoes.com/product/j-fontini-14-1080-tan-formal-moccasin", "https://kurlon.com/products/snow", "https://sndb.in/product/potassium-bicarbonate/",
                 "https://x.com/product/privacy-screen-protector-12345", "https://www.hopscotch.in/products/15172/boys-sherwani"):
        assert ok(good), good


def test_c_prefix_category_pages_are_listings_but_b_and_h_product_urls_are_not():
    from app.scraper.trust import is_listing_url
    assert is_listing_url("https://www.boulanger.com/c/borne-de-recharge-electrique")
    assert is_listing_url("https://vans.com/en-us/c/new-arrivals-5250")
    assert not is_listing_url("https://www.bhphotovideo.com/c/product/1234567-REG/sony_wh1000xm5.html")   # 'product' marker present
    assert not is_listing_url("https://www.example.com/p/c-clamp-12-inch/123456")


def test_promo_badges_site_chrome_and_the_page_itself_are_not_product_images():
    from app.services.image_resolver import is_valid_product_image_url as ok, normalize_product_image_url as norm
    for bad in ("https://rukminim1.flixcart.com/www/25/25/promos/06/11/2017/88a36c83-806c-4523-9b9e-38085e342e83.png?q=100",
                "https://www.vijaysales.com/content/experience-fragments/vijaysaleswebsite/in/en/header/header-sections/mobile-menu.png",
                "https://www.vijaysales.com/content/dam/vijaysaleswebsite/in/en/common/header/navigation-card/31-01-25/Trending.jpg"):
        assert not ok(bad), bad
    for good in ("https://rukminim2.flixcart.com/image/416/416/xif0q/mobile/abc/def.jpeg", "https://m.media-amazon.com/images/I/61cSeSAUAwL.jpg",
                 "https://cdn.shopify.com/s/files/1/0000/0001/products/shirt.jpg", "https://www.vijaysales.com/content/dam/vijaysaleswebsite/in/en/products/cooler.jpg"):
        assert ok(good), good
    page = "https://www.vijaysales.com/p/200261/kenstar-90-ltrs-desert-air-cooler"
    assert norm("/p/200261/kenstar-90-ltrs-desert-air-cooler", page) is None      # an <img src> that resolves to the page itself
    assert norm("#", page) is None and norm("?", page) is None
    assert norm("/media/cooler.jpg", page) == "https://www.vijaysales.com/media/cooler.jpg"


def test_image_candidates_are_ranked_by_the_products_own_id_and_site_furniture_goes_last():
    from app.services.image_resolver import rank_image_candidates, is_valid_product_image_url
    page = "https://www.vijaysales.com/p/200261/kenstar-90-ltrs-desert-air-cooler-snowcoolhc90-white"
    candidates = [
        "https://www.vijaysales.com/content/dam/vijaysaleswebsite/in/en/static-pages/homepage/images/banner/match-2025/sbr_d.jpg",
        "https://www.vijaysales.com/content/dam/vijaysaleswebsite/images/desktop/vs-plus.png",
        "https://www.vijaysales.com/media/catalog/product/2/0/200261_1_.jpg?optimize=medium&height=500&width=500",
        "https://www.vijaysales.com/media/catalog/product/2/0/200261_2_.jpg?optimize=medium&height=500&width=500",
        "https://www.vijaysales.com/content/dam/x/combo-offers.png",
    ]
    ranked = rank_image_candidates([c for c in candidates if is_valid_product_image_url(c)], page)
    assert ranked[0].endswith("200261_1_.jpg?optimize=medium&height=500&width=500") and ranked[1].endswith("200261_2_.jpg?optimize=medium&height=500&width=500")
    # nothing distinguishes these: the original order is kept
    plain = ["https://cdn.example.com/a.jpg", "https://cdn.example.com/b.jpg", "https://cdn.example.com/c.jpg"]
    assert rank_image_candidates(plain, "https://www.example.com/p/thing") == plain
    # store placeholders and UI glyphs are not product images at all
    for bad in ("https://img1a.flixcart.com/batman-returns/batman-returns/p/images/broken_link-49d9b.png",
                "https://www.vijaysales.com/content/dam/vijaysaleswebsite/feedback-form/close.png"):
        assert not is_valid_product_image_url(bad), bad


def _patched_cascade(monkeypatch):
    from app.scraper import enterprise_api_resolvers as ear
    calls = []

    async def fake_try_resolve(self, url, domain):
        calls.append(url)
        return None, None

    async def no_network(self, url, proxy):
        return None, 500

    class _Recorder:
        try_resolve = fake_try_resolve

    # The cascade imports the module-level INSTANCE, so that is what must be replaced (another test may already have swapped it).
    monkeypatch.setattr(ear, "enterprise_api_resolvers", _Recorder())
    monkeypatch.setattr(ScraperCascade, "_layer_1_httpx", no_network)
    monkeypatch.setattr(ScraperCascade, "_layer_2_curl_cffi", no_network)
    return calls


def test_search_card_resolvers_are_not_asked_about_non_product_urls(monkeypatch):
    """The Flipkart resolver searches the store for a title built from the URL slug; a flights/travel page must not be answered with some product."""
    calls = _patched_cascade(monkeypatch)
    asyncio.run(ScraperCascade().scrape("https://www.flipkart.com/flights-travel-uhp-at-store?marketplace=FKT"))
    assert calls == []


def test_search_card_resolvers_are_still_asked_about_real_product_urls(monkeypatch):
    calls = _patched_cascade(monkeypatch)
    asyncio.run(ScraperCascade().scrape("https://www.flipkart.com/samsung-galaxy-s23-5g-cream-128-gb/p/itmc77ff94cdf044"))
    assert len(calls) == 1



def test_flipkart_and_myntra_product_urls_have_store_specific_proof():
    from app.services.store_registry import is_genuine_product_pdp_url as ok
    assert ok("https://www.flipkart.com/samsung-galaxy-s23-5g-cream-128-gb/p/itmc77ff94cdf044?pid=MOBGMFFXURCVYANE")
    assert ok("https://www.flipkart.com/p/anything?pid=MOBGMFFXURCVYANE")
    assert not ok("https://www.flipkart.com/flights-travel-uhp-at-store?marketplace=FKT")
    assert not ok("https://www.flipkart.com/mobiles/samsung~galaxy/pr?sid=tyy%2C4io")
    assert ok("https://www.myntra.com/tshirts/roadster/roadster-men-black-tshirt/12345678/buy")
    assert not ok("https://www.myntra.com/men-tshirts-and-polos-for-summer")


def test_nameless_sale_price_in_some_script_is_not_this_products():
    # OnePlus: an accessory carousel's {"salePrice": 2499} was read as the phone's price
    html = ('<html><head><title>OnePlus Nord CE6 Lite</title></head><body><h1>OnePlus Nord CE6 Lite</h1>'
            '<script>var carousel={"items":[{"salePrice":2499,"sku":"ADP80"}]};</script></body></html>')
    data = _parse(html, "https://www.example-phones.in/oneplus-nord-ce6-lite")
    assert not data.price or data.price != 2499
