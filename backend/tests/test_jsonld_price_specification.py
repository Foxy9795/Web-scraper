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
