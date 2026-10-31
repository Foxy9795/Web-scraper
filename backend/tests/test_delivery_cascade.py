"""The fourth way: main address, then other saved addresses (nearest first), then the capital city of the store's country; the answer for any other place
is labelled and never becomes the person's price."""
import types

from app.api import addresses as addr_api
from app.services import market_views as mvs
from app.services import delivery_quotes as dq


def kinds(got):
    return [(c["kind"], c["country"], c["postcode"]) for c in got]


def test_main_then_nearest_other_then_capital_of_the_stores_country():
    got = mvs.candidate_locations("shop.example", [("IN", "500032"), ("IN", "560001"), ("IN", "500081")], [], store_cc="IN")
    assert kinds(got) == [("default_address", "IN", "500032"), ("saved_address", "IN", "500081"), ("saved_address", "IN", "560001"), ("fallback_capital", "IN", "110001")]


def test_the_stores_registry_country_decides_the_capital_not_only_its_domain():
    # flipkart.com has no country ending: without the registry's country no capital would be tried
    assert [c["kind"] for c in mvs.candidate_locations("flipkart.com", [("IN", "500032")], [])] == ["default_address"]
    got = mvs.candidate_locations("flipkart.com", [("US", "10001")], [], store_cc="IN")
    assert kinds(got)[-1] == ("fallback_capital", "IN", "110001")


def test_a_place_without_a_pin_is_never_asked_about():
    got = mvs.candidate_locations("amazon.com", [("IN", "500032"), ("IN", "")], [])
    assert all(c["postcode"] for c in got)


def test_the_capital_is_not_repeated_when_it_is_the_main_address():
    got = mvs.candidate_locations("amazon.in", [("IN", "110001")], [])
    assert kinds(got) == [("default_address", "IN", "110001")]


def test_old_saved_quotes_are_judged_again():
    page = {"basis": "STORE_PAGE_STATED", "provider": "store page", "amount": 0.0, "inputs": {}}
    assert addr_api._still_valid(page) is None                       # a figure a page stated for nobody in particular
    zero = {"basis": "STORE_CART_QUOTE", "provider": "Shopify cart", "amount": 0.0, "inputs": {"delivery_text": "No shipping options available"}}
    assert addr_api._still_valid(zero) is None                       # 0.00 next to "no shipping options" is a refusal
    ok = {"basis": "STORE_CART_QUOTE", "provider": "Shopify cart", "amount": 4.5, "inputs": {"delivery_text": "Standard"}}
    assert addr_api._still_valid(ok) is ok


def test_a_fallback_answer_is_labelled_and_comes_from_another_place():
    listing = types.SimpleNamespace(market_json='{"fallbacks": {"IN-500032": {"delivery_cost": 6.0, "currency": "USD", "delivery_min_days": 3, "delivery_max_days": 5, "location_kind": "fallback_capital", "country": "US", "postal": "20500"}}}')
    fb = addr_api._fallback_for(listing, {}, ("IN", "500032"))
    assert fb["kind"] == "fallback_capital" and fb["postcode"] == "20500" and fb["amount"] == 6.0
    saved = {"US-20500": [dq.make_quote("store_to_dest", "Shopify cart", amount=7.0, currency="USD", basis="STORE_CART_QUOTE", ships=True,
                                         inputs={"address_kind": "fallback_capital", "address_label": "capital"})]}
    fb2 = addr_api._fallback_for(types.SimpleNamespace(market_json="{}"), saved, ("IN", "500032"))
    assert fb2["kind"] == "fallback_capital" and fb2["amount"] == 7.0 and fb2["postcode"] == "20500"
    assert addr_api._fallback_for(types.SimpleNamespace(market_json="{}"), {}, ("IN", "500032")) is None


async def test_an_ordinary_scrape_never_gets_the_persons_pin():
    # the PIN goes to a store only from the delivery read the person asks for, never as a side effect of reading a price
    assert await mvs.scrape_default_locations() == []
