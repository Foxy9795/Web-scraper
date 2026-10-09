"""A DOM price is corroborated when the page's own embedded product data states the same price next to the product's id or title words."""
from app.scraper.corroboration import AGREE, SINGLE, assess, embedded_price_agrees

URL = "https://www.croma.com/google-fitbit-air-fitness-tracker/p/309676"
TITLE = "Google Fitbit Air Fitness Tracker with Optical Heart Rate"


def _page(script):
    return f"<html><head><script>{script}</script></head><body><span class='amount'>₹13,999</span></body></html>"


def test_data_layer_with_product_id_confirms():
    html = _page('dataLayer.push({"event":"view_item","ecommerce":{"items":[{"item_id":"309676","item_name":"Fitbit Air","price":13999}]}});')
    assert embedded_price_agrees(13999.0, html, TITLE, URL)
    assert assess(13999.0, html, "INR", title=TITLE, url=URL) == AGREE


def test_title_words_also_tie_the_price_to_this_product():
    html = _page('window.__STATE__={"product":{"name":"Google Fitbit Air Fitness Tracker","sellingPrice":"13,999.00"}}')
    assert embedded_price_agrees(13999.0, html, TITLE, URL)


def test_another_products_price_does_not_confirm_or_conflict():
    html = _page('dataLayer.push({"items":[{"item_id":"111111","item_name":"Boat Airdopes","price":13999}]});')
    assert not embedded_price_agrees(13999.0, html, TITLE, URL)
    assert assess(12999.0, html, "INR", title=TITLE, url=URL) == SINGLE


def test_different_price_for_this_product_does_not_confirm():
    html = _page('dataLayer.push({"items":[{"item_id":"309676","price":14999}]});')
    assert not embedded_price_agrees(13999.0, html, TITLE, URL)


def test_nested_value_in_the_pages_own_pdp_state_confirms():
    html = _page('window.__STATE__={"pdpPriceReducer":{"pdpPriceData":{"sellingPrice":{"value":"13999.00"},"mrp":{"value":"14999.00"}}}}')
    assert embedded_price_agrees(13999.0, html, "Something Else Entirely", "https://www.croma.com/x/p/1")


def test_escaped_json_inside_a_string_confirms():
    url = "https://www.liverpool.com.mx/tienda/pdp/lavadora-19-kg/1183186473"
    html = _page('window.__STATE__="{\\"productId\\":\\"1183186473\\",\\"priceInfo\\":{\\"promoPrice\\":{\\"price\\":7251.51}}}"')
    assert embedded_price_agrees(7251.51, html, "Lavadora 19 kg", url)
