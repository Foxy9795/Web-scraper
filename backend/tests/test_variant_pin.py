"""A tracked listing stays on the variant (colour / capacity / ASIN / URL option) it was tracked with."""
import json

from app.services import variant_pin as vp


def test_pin_from_first_reading_and_confirmed_on_same_variant():
    js = vp.with_pin(None, "Apple iPhone 15 Pro 256GB Natural Titanium", "https://shop.example.com/iphone")
    pin = vp.read_pin(js)
    assert pin["storage"] == ["256GB"] and pin["colours"] == ["natural", "titanium"]
    assert vp.verdict(pin, "iPhone 15 Pro 256 GB - Natural Titanium", None)[0] == "confirmed"


def test_other_colour_or_capacity_is_a_mismatch():
    pin = vp.read_pin(vp.with_pin(None, "iPhone 15 256GB Blue", "https://x.example.com/p"))
    assert vp.verdict(pin, "iPhone 15 256GB Black", None)[0] == "mismatch"
    assert vp.verdict(pin, "iPhone 15 512GB Blue", None)[0] == "mismatch"


def test_page_that_no_longer_states_the_colour_is_unconfirmed_not_silently_updated():
    pin = vp.read_pin(vp.with_pin(None, "iPhone 15 256GB Blue", "https://x.example.com/p"))
    state, why = vp.verdict(pin, "Apple iPhone 15", None)
    assert state == "unconfirmed" and "colour" in why and "capacity" in why


def test_url_option_and_amazon_asin_are_pinned():
    pin = vp.read_pin(vp.with_pin(None, "Shirt", "https://s.example.com/p?variant=123&utm_source=x"))
    assert pin["params"] == {"variant": "123"}
    assert vp.verdict(pin, "Shirt", "https://s.example.com/p?variant=999")[0] == "mismatch"
    asin = vp.read_pin(vp.with_pin(None, "Phone", "https://www.amazon.com/dp/B0ABCDEFGH"))
    assert vp.verdict(asin, "Phone", "https://www.amazon.com/dp/B0ZZZZZZZZ")[0] == "mismatch"
    assert vp.verdict(asin, "Phone", "https://www.amazon.com/dp/B0ABCDEFGH")[0] == "confirmed"


def test_no_pin_when_nothing_is_stated_and_fresh_snapshot_keeps_the_pin():
    assert vp.with_pin(None, "Plain Kettle", "https://x.example.com/k") is None
    assert vp.verdict(None, "anything", None)[0] == "confirmed"
    old = vp.with_pin(json.dumps({"summary": None}), "Phone 128GB Red", "https://x.example.com/p")
    merged = vp.carry_pin(json.dumps({"summary": {"variants": []}}), old, "unconfirmed")
    assert vp.read_pin(merged)["storage"] == ["128GB"] and vp.read_status(merged)[0] == "unconfirmed"
    assert vp.read_status(vp.set_status(merged, "mismatch", "now Blue"))[0] == "mismatch"
