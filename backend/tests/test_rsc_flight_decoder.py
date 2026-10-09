"""Next.js flight-data decoding: the page's own product only, split chunks reassembled, nothing guessed."""
import json

from app.scraper.rsc_flight_decoder import decode_product, flight_text, product_candidates


def _html(lines, title="", chunk_size=60):
    """Build a page whose flight stream carries `lines`, split into awkward chunks the way Next streams them."""
    stream = "".join(f"{i + 1}:{json.dumps(line) if isinstance(line, (dict, list)) else line}\n" for i, line in enumerate(lines))
    pushes = [f"self.__next_f.push([1,{json.dumps(stream[i:i + chunk_size])}])" for i in range(0, len(stream), chunk_size)]
    head = f"<title>{title}</title>" if title else ""
    return f"<html><head>{head}</head><body><h1>{title}</h1><script>{'</script><script>'.join(pushes)}</script></body></html>"


PRODUCT = {"product": {"name": "Aero Trail Runner 2", "price": {"value": 119.5, "currency": "EUR"}, "listPrice": 149, "sku": "ATR-2", "availability": "InStock", "image": {"url": "https://cdn.example.com/atr2.jpg"}}}
CAROUSEL = {"related": [{"name": "Cheap Socks Three Pack", "price": 9.99, "sku": "SOX-3"}, {"name": "Aero Trail Runner 1", "price": 89.0, "sku": "ATR-1"}]}


def test_stream_is_reassembled_across_chunks():
    html = _html([PRODUCT], "Aero Trail Runner 2", chunk_size=37)
    assert "Aero Trail Runner 2" in flight_text(html)
    data = decode_product(html, "Aero Trail Runner 2", "https://shop.example.eu/p/atr-2", "shop.example.eu")
    assert (data.title, data.price, data.original_price, data.currency, data.sku) == ("Aero Trail Runner 2", 119.5, 149.0, "EUR", "ATR-2")
    assert data.image_url == "https://cdn.example.com/atr2.jpg" and data.resolution_layer == "L3_EMBEDDED_RSC"


def test_the_page_own_product_wins_over_carousel_items():
    html = _html([CAROUSEL, PRODUCT], "Aero Trail Runner 2")
    assert len(product_candidates(html)) == 3
    data = decode_product(html, "Aero Trail Runner 2 | Example Shop", "https://x.example.com/p", "x.example.com")
    assert data.price == 119.5 and data.sku == "ATR-2"            # not the 9.99 socks, and not the near-name "Runner 1"


def test_no_page_title_and_several_products_means_no_guess():
    assert decode_product(_html([CAROUSEL, PRODUCT]), "", "https://x.example.com/p", "x.example.com") is None
    only = decode_product(_html([PRODUCT]), "", "https://x.example.com/p", "x.example.com")
    assert only is not None and only.price == 119.5


def test_title_that_matches_nothing_gives_nothing():
    assert decode_product(_html([CAROUSEL]), "Completely Different Product Name", "https://x.example.com/p", "x.example.com") is None


def test_stock_only_from_an_explicit_field():
    unknown = decode_product(_html([{"product": {"name": "Plain Mug Blue", "price": 12.0}}]), "Plain Mug Blue", "", "")
    assert unknown.in_stock_known is False
    out = decode_product(_html([{"product": {"name": "Plain Mug Blue", "price": 12.0, "inStock": False}}]), "Plain Mug Blue", "", "")
    assert out.in_stock is False and out.in_stock_known is True
    sold = decode_product(_html([{"product": {"name": "Plain Mug Blue", "price": 12.0, "availability": "https://schema.org/OutOfStock"}}]), "Plain Mug Blue", "", "")
    assert sold.in_stock is False


def test_minor_unit_fields_are_not_read_as_prices():
    html = _html([{"product": {"name": "Plain Mug Blue", "centAmount": 1299}}])
    assert product_candidates(html) == []


def test_currency_falls_back_to_the_domain_default_then_usd():
    html = _html([{"product": {"name": "Plain Mug Blue", "price": "1,299.00"}}])
    assert decode_product(html, "Plain Mug Blue", "", "", default_currency="INR").currency == "INR"
    assert decode_product(html, "Plain Mug Blue", "", "").currency == "USD"
    assert decode_product(html, "Plain Mug Blue", "", "").price == 1299.0


def test_pages_without_flight_data_or_with_broken_chunks_are_safe():
    assert decode_product("<html><h1>x</h1></html>", "x") is None
    assert flight_text("self.__next_f.push([1,\"unterminated") == ""
    assert decode_product("<script>self.__next_f.push([1,\"3:{broken json\\n\"])</script>", "x") is None


def test_a_different_model_number_is_a_different_product():
    older = {"product": {"name": "Aero Trail Runner 1", "price": 89.0, "sku": "ATR-1"}}
    assert decode_product(_html([older]), "Aero Trail Runner 2", "https://x.example.com/p", "x.example.com") is None
    assert decode_product(_html([older]), "Aero Trail Runner 1", "https://x.example.com/p", "x.example.com").sku == "ATR-1"
