"""Price from the page's own embedded data / API responses, only from the object that carries the URL's own product id."""
import json

from app.scraper.embedded_by_id import product_by_url_id, url_ids

URL = "https://www.example-store.com/products/15172/boys-sherwani"


def _page(*blobs, kind='id="__NEXT_DATA__" type="application/json"'):
    return "<html><body>" + "".join(f"<script {kind}>{json.dumps(b)}</script>" for b in blobs) + "</body></html>"


def test_ids_from_url():
    assert "15172" in url_ids(URL)
    assert "e486614" in url_ids("https://www.uniqlo.com/jp/ja/products/E486614-000/00")
    assert url_ids("https://www.example.com/collections/summer") == []


def test_object_with_the_url_id_gives_name_price_currency():
    state = {"props": {"pageProps": {
        "product": {"id": 15172, "name": "Boys Sherwani", "prices": {"finalPrice": 1749, "currency": "INR"}},
        "related": [{"id": 99999, "name": "Kurta Set", "price": 999}],
    }}}
    assert product_by_url_id(_page(state), URL) == ("Boys Sherwani", 1749.0, "INR")


def test_related_products_alone_give_nothing():
    state = {"related": [{"id": 99999, "name": "Kurta Set", "price": 999}]}
    assert product_by_url_id(_page(state), URL) is None


def test_two_different_prices_for_the_same_id_are_ambiguous():
    blobs = [{"product": {"id": "15172", "name": "Boys Sherwani", "price": 1749}},
             {"memberProduct": {"id": "15172", "name": "Boys Sherwani", "price": 1499}}]
    assert product_by_url_id(_page(*blobs), URL) is None


def test_network_json_captured_by_the_browser_layer_counts():
    api = {"data": {"item": {"sku": "15172", "title": "Boys Sherwani", "sellingPrice": "1,749.00"}}}
    assert product_by_url_id(_page(api, kind='type="application/x-pricehound-network"'), URL)[1] == 1749.0
