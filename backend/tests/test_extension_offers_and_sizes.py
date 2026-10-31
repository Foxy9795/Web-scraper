from app.api.extension import _lowest_new_offer
from app.services import variant_pin


def test_lowest_new_offer_ignores_used_and_other_currency():
    offers = [
        {"seller": "A", "price_text": "$59.99", "condition": "new"},
        {"seller": "B", "price_text": "$41.00", "condition": "used"},
        {"seller": "C", "price_text": "£30.00", "condition": "new"},
        {"seller": "D", "price_text": "$49.50", "condition": "new"},
        {"seller": "E", "price_text": "free", "condition": "new"},
    ]
    best = _lowest_new_offer(offers, "USD")
    assert best == {"price": 49.5, "seller": "D"}


def test_no_new_offer_gives_none():
    assert _lowest_new_offer([{"price_text": "$5", "condition": "used"}], "USD") is None
    assert _lowest_new_offer([], "USD") is None


def test_quantity_runs_are_not_sizes():
    assert not variant_pin._plausible_sizes(["1", "2", "3", "4", "5", "21"])
    assert not variant_pin._plausible_sizes([str(n) for n in range(1, 10)])


def test_real_size_runs_stay():
    assert variant_pin._plausible_sizes(["7", "7.5", "8", "8.5", "9"])
    assert variant_pin._plausible_sizes(["36", "37", "38", "39"])
    assert variant_pin._plausible_sizes(["S", "M", "L", "XL"])


def test_dollar_offer_on_non_dollar_store_is_skipped():
    from app.api.extension import _lowest_new_offer
    assert _lowest_new_offer([{"price_text": "US$ 20.00", "condition": "new"}], "GBP") is None
    assert _lowest_new_offer([{"price_text": "$20.00", "condition": "new"}], "USD") == {"price": 20.0, "seller": None}
    assert _lowest_new_offer([{"price_text": "$20.00", "condition": "unknown"}], "USD") is None


def test_apply_offer_price_gives_priceless_amazon_read_the_cheapest_new_offer():
    from app.scraper.base_parser import ScrapedData
    from app.scraper.buying_options import apply_offer_price
    d = ScrapedData(title="Xbox Series S 512GB", price=None, currency="EUR")
    offers = [{"seller": "Amazon", "price_text": "€ 228,00", "condition": "new"}, {"seller": "X", "price_text": "€ 190,00", "condition": "used"}]
    assert apply_offer_price(d, offers) is True
    assert d.price == 228.0 and d.seller_name == "Amazon" and d.in_stock_known is True
    d2 = ScrapedData(title="Xbox", price=10.0, currency="EUR")
    assert apply_offer_price(d2, offers) is False and d2.price == 10.0      # a featured price is never replaced


def test_a_structured_price_means_in_stock_but_markup_cards_and_amazon_do_not():
    from types import SimpleNamespace as NS
    from app.services.stock_inference import assume_in_stock, effective_stock_status
    from app.scraper.base_parser import ScrapedData

    def fresh(**kw):
        d = ScrapedData(title="X", price=10.0, currency="USD", **kw)
        object.__setattr__(d, "in_stock_known", False)
        return d

    ok = fresh(price_source="PAGE_STRUCTURED")
    assert assume_in_stock(ok, "shop.example") is True and ok.stock_status == "in_stock"
    dom = fresh(price_source="PAGE_DOM")      # a price read from visible markup says nothing about stock
    assert assume_in_stock(dom, "shop.example") is False and dom.stock_status == "unknown"
    amazon = fresh(price_source="PAGE_STRUCTURED")      # Amazon pages state availability; its card / other-seller prices exist for 'Currently unavailable' items
    assert assume_in_stock(amazon, "amazon.ae") is False and amazon.stock_status == "unknown"
    layer = fresh(price_source="PAGE_STRUCTURED", resolution_layer="L0_AMAZON_AE")
    assert assume_in_stock(layer, "shop.example") is False
    api = fresh(price_source="OFFICIAL_API")      # a store API states no stock (Target)
    assert assume_in_stock(api, "target.com") is False
    signalled = fresh(price_source="PAGE_STRUCTURED", availability_detail="no_featured_offer")
    assert assume_in_stock(signalled, "shop.example") is False and signalled.stock_status == "unknown"
    row = NS(stock_status="unknown", in_stock=True, current_price=5.0, scrape_error=None, availability_detail=None, ships_to_location=None, price_source="PAGE_STRUCTURED",
             last_scraped_at=None, url="https://shop.example/p/1", scrape_layer_used="L1_HTTPX")
    assert effective_stock_status(row) == "in_stock"
    assert effective_stock_status(NS(**{**row.__dict__, "url": "https://www.amazon.ae/dp/B0CTD76W9C", "scrape_layer_used": "L0_AMAZON_AE"})) == "unknown"
    assert effective_stock_status(NS(**{**row.__dict__, "price_source": "PAGE_DOM"})) == "unknown"
    assert effective_stock_status(NS(**{**row.__dict__, "price_source": "SEARCH_CARD"})) == "unknown"
    assert effective_stock_status(NS(**{**row.__dict__, "scrape_error": "boom"})) == "unknown"


def test_a_server_read_amazon_out_of_stock_is_not_stated_until_the_owners_browser_read_it():
    from types import SimpleNamespace as NS
    from app.services.stock_inference import effective_stock_status
    base = dict(stock_status="out_of_stock", in_stock=False, url="https://www.amazon.co.uk/dp/B0F8BR2H6Z", last_scraped_at=None, current_price=979.0)
    assert effective_stock_status(NS(**base, scrape_layer_used="L0_AMAZON_UK")) == "unknown"
    assert effective_stock_status(NS(**base, scrape_layer_used="BROWSER_EXTENSION")) == "out_of_stock"
    assert effective_stock_status(NS(**{**base, "url": "https://shop.example.com/p/1"}, scrape_layer_used="L1")) == "out_of_stock"
