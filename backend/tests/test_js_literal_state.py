"""Embedded page state is often a JavaScript literal, not JSON (unquoted keys, single quotes, trailing commas): chompjs reads it."""
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor, _lenient_loads

LITERAL = """<html><body><script>
window.__STORE_STATE__ = {
  catalog: { item: { name: 'Acme Trail Shoe', price: 89.5, salePrice: 79.5, }, },
  related: [ { name: 'Sock', price: 5 }, ],
};
</script></body></html>"""


def test_a_js_literal_with_unquoted_keys_and_trailing_commas_is_read():
    data = EmbeddedStateExtractor.extract(LITERAL, "https://shop.example/p/acme-trail-shoe", "shop.example")
    assert data is not None
    assert data.title == "Acme Trail Shoe"
    assert data.resolution_layer == "L3_EMBEDDED_JS_LITERAL"
    assert data.price in (79.5, 89.5)   # the record's own price fields; the page's sale/current choice is the extractor's existing rule


def test_lenient_loads_prefers_strict_json_and_falls_back():
    assert _lenient_loads('{"a": 1}') == {"a": 1}
    assert _lenient_loads("{a: 1, 'b': [2, 3,],}") == {"a": 1, "b": [2, 3]}


def test_a_state_assignment_without_a_price_is_ignored():
    html = "<script>window.__APP_DATA__ = {user: {name: 'Sam'}, theme: 'dark'};</script>"
    assert EmbeddedStateExtractor.extract(html, "https://shop.example/p/x", "shop.example") is None
