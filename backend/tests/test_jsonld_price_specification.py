"""An offer whose selling price is stated only in priceSpecification (Sam's Club) is read; list/strikethrough entries never are."""
import json

from app.scraper.jsonld_extractor import extract_schema_jsonld


def _page(offer):
    ld = {"@context": "https://schema.org", "@type": "Product", "name": "Energizer Recharge Power Plus AA/AAA 10 pk", "offers": offer}
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body></body></html>'


def test_unit_price_specification_is_the_selling_price():
    offer = {"@type": "Offer", "availability": "https://schema.org/InStock",
             "priceSpecification": [{"@type": "UnitPriceSpecification", "priceCurrency": "USD", "price": 24.18},
                                    {"@type": "UnitPriceSpecification", "priceType": "https://schema.org/ListPrice", "priceCurrency": "USD", "price": 29.98}]}
    d = extract_schema_jsonld(_page(offer), "https://www.samsclub.com/ip/Energizer-Recharge/13594874061")
    assert d is not None and d.price == 24.18 and d.currency == "USD"


def test_only_a_list_price_specification_gives_no_price():
    offer = {"@type": "Offer", "priceSpecification": {"@type": "UnitPriceSpecification", "priceType": "https://schema.org/ListPrice", "price": 29.98}}
    d = extract_schema_jsonld(_page(offer), "https://www.samsclub.com/ip/Energizer-Recharge/13594874061")
    assert d is None or not d.price


def test_linked_offer_and_price_specification_are_read_across_scripts():
    from app.scraper.cascade import ScraperCascade

    page = _page({"@id": "#offer"})
    definitions = [
        {"@id": "#offer", "@type": "Offer", "availability": {"@id": "https://schema.org/LimitedAvailability"},
         "priceSpecification": [{"@id": "#shipping"}, {"@id": "#sale"}]},
        {"@id": "#shipping", "@type": "DeliveryChargeSpecification", "price": 4, "priceCurrency": "EUR"},
        {"@id": "#sale", "@type": "UnitPriceSpecification", "price": "29,90 EUR"},
    ]
    page = page.replace("</head>", f'<script type="application/ld+json">{json.dumps(definitions)}</script></head>')
    data, _ = ScraperCascade().extract_from_rendered_html(page, "https://shop.example.com/p/energizer")
    assert data is not None
    assert (data.price, data.currency, data.stock_status) == (29.90, "EUR", "in_stock")


def test_non_purchase_price_specs_and_cross_currency_list_prices_are_ignored():
    offers = {"availability": None, "priceSpecification": [
        {"price": 3, "priceCurrency": "USD", "billingDuration": "P1M"},
        {"price": 15, "priceCurrency": "USD", "validForMemberTier": {"@id": "#gold"}},
        {"price": 29, "priceCurrency": "USD"},
        {"price": 50, "priceCurrency": "EUR", "priceType": "ListPrice"},
    ]}
    data = extract_schema_jsonld(_page(offers), "https://shop.example.com/p/energizer")
    assert data is not None
    assert (data.price, data.currency, data.original_price, data.stock_status) == (29, "USD", 29, "unknown")


def test_confirmed_stock_wins_over_a_cheaper_offer_with_unknown_stock():
    offers = [{"price": 15, "priceCurrency": "USD", "availability": "unrecognized"},
              {"price": 29, "priceCurrency": "USD", "availability": "https://schema.org/OnlineOnly"}]
    data = extract_schema_jsonld(_page(offers), "https://shop.example.com/p/energizer")
    assert data is not None and (data.price, data.stock_status) == (29, "in_stock")


def test_conflicting_currency_evidence_is_not_saved_by_either_schema_parser():
    from app.scraper.base_parser import BaseStoreParser

    html = _page({"price": "29,90 EUR", "priceCurrency": "USD"})
    url = "https://shop.example.com/p/energizer"
    assert extract_schema_jsonld(html, url) is None
    fallback = BaseStoreParser().parse(html, url)
    assert fallback is None or not fallback.price


def test_checked_sku_price_beats_cheaper_denominations():
    html = _page({"@type": "AggregateOffer", "priceCurrency": "INR", "offers": [
        {"price": 3399}, {"price": 1699}, {"price": 999},
    ]}).replace("</body>", """
        <input type="radio" checked name="sku-selector" id="gift-2">
        <label for="gift-2">₹3,399.00</label>
        <input type="radio" name="sku-selector" id="gift-1">
        <label for="gift-1">₹999.00</label>
        </body>""")
    data = extract_schema_jsonld(html, "https://shop.example.com/p/gift-card")
    assert data is not None and (data.price, data.currency) == (3399.0, "INR")
