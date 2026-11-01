"""The extension's no-price path must read out-of-stock wording the shopper can see, not words in scripts or hidden templates (advisor finding 2026-11-01: one Amazon read marked four storefronts out of stock)."""
from app.api.extension import _visibly_unavailable


def test_a_word_only_in_a_script_or_hidden_template_is_not_out_of_stock():
    html = "<html><body><h1>Phone</h1><script>var t='Currently unavailable';</script><template><p>Out of stock</p></template><div id='buybox-see-all-buying-choices'><a>See All Buying Options</a></div></body></html>"
    assert _visibly_unavailable(html) is False


def test_visible_wording_without_a_cart_control_is_out_of_stock():
    assert _visibly_unavailable("<html><body><h1>Phone</h1><p>Currently unavailable.</p></body></html>") is True


def test_visible_wording_with_an_active_add_to_cart_is_not_out_of_stock():
    assert _visibly_unavailable("<html><body><p>Out of stock in red</p><button id='add-to-cart-button'>Add to cart</button></body></html>") is False
