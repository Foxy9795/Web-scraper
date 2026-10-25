"""
VTEX catalog and Shopify-myshopify readers (scraper/platform_apis_extra.py), tested offline.

Fixtures: the Shopify product JSON is a RECORDING (shopify_cc_moonrise.js.json) and the shop declaration is read from a RECORDED page (ugreen.com, saved by the coverage run).
No VTEX store has been recorded yet (no live calls are allowed here), so vtex_catalog_search_documented_shape.json is built from VTEX's documented response shape with
invented values: it tests the parser's rules, not any real store's data.
"""
import asyncio
import copy
import gzip
import json
from pathlib import Path

from app.scraper import platform_apis_extra as ex

FIX = Path(__file__).parent / "fixtures" / "official_api"
MOONRISE = json.loads((FIX / "shopify_cc_moonrise.js.json").read_text(encoding="utf-8"))
VTEX = json.loads((FIX / "vtex_catalog_search_documented_shape.json").read_text(encoding="utf-8"))
UGREEN_PAGE = gzip.decompress((FIX / "ugreen_page_shopify_declaration.html.gz").read_bytes()).decode("utf-8", errors="replace")
SHOPIFY_URL = "https://fellowproducts.com/products/cc-moonrise"
VTEX_URL = "https://www.exemplo.com.br/fritadeira-air-fryer-4l-preta/p"


# ── Shopify: the store's own myshopify host ─────────────────────────────────────────────────────────────────────────────────────

def test_the_myshopify_host_is_read_only_from_the_stores_own_declaration():
    assert ex.myshopify_host(UGREEN_PAGE) == "ugreen-brandsite.myshopify.com"
    assert ex.myshopify_host("<a href='https://other-shop.myshopify.com/'>x</a>") is None            # a link is not a declaration
    assert ex.myshopify_host('<script>Shopify.shop = "evil.example.com";</script>') is None
    two = '<script>Shopify.shop = "a-shop.myshopify.com";</script><script>Shopify.shop = "b-shop.myshopify.com";</script>'
    assert ex.myshopify_host(two) is None                                                                # two shops: not one store's page
    assert ex.myshopify_host("") is None


def test_the_recorded_product_json_parses_through_the_myshopify_reader_with_the_same_rules():
    data = ex.parse_myshopify_product(copy.deepcopy(MOONRISE), "USD", SHOPIFY_URL, "fellow-prod.myshopify.com")
    assert (data.price, data.currency, data.title) == (25.0, "USD", "Moonrise")
    assert data.resolution_layer == "L2B_SHOPIFY_MYSHOPIFY_JS" and data.winning_selector.startswith("shopify:fellow-prod.myshopify.com/products/cc-moonrise.js")
    assert data.price_source == "OFFICIAL_API" and data.identity_verified and data.in_stock_known


def test_myshopify_refuses_a_wrong_handle_a_missing_currency_and_a_foreign_host():
    other = copy.deepcopy(MOONRISE)
    other["handle"] = "something-else"
    assert ex.parse_myshopify_product(other, "USD", SHOPIFY_URL, "fellow-prod.myshopify.com") is None
    assert ex.parse_myshopify_product(copy.deepcopy(MOONRISE), None, SHOPIFY_URL, "fellow-prod.myshopify.com") is None
    assert ex.parse_myshopify_product(copy.deepcopy(MOONRISE), "USD", SHOPIFY_URL, "evil.example.com") is None


# ── VTEX ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_vtex_slug_and_account_come_from_the_url_and_the_stores_own_page():
    assert ex.vtex_slug(VTEX_URL) == "fritadeira-air-fryer-4l-preta"
    assert ex.vtex_slug("https://www.exemplo.com.br/pt-br/fritadeira-air-fryer-4l-preta/p") == "fritadeira-air-fryer-4l-preta"
    assert ex.vtex_slug("https://www.exemplo.com.br/eletrodomesticos") is None and ex.vtex_slug("https://www.exemplo.com.br/") is None
    page = '<link href="https://exemplo.vtexcommercestable.com.br/api/x">'
    assert ex.vtex_account(page) == "exemplo"
    assert ex.vtex_account("<a href='https://exemplo.vtexcommercestable.com.br/a'></a><a href='https://rival.vtexcommercestable.com.br/b'></a>") is None   # two accounts: not sure whose
    assert ex.vtex_account("<html>no platform here</html>") is None


def test_search_urls_use_fq_by_id_and_the_documented_slug_form_otherwise():
    base = "https://www.exemplo.com.br"
    assert ex.vtex_search_url(base, "x", product_id="4482") == base + "/api/catalog_system/pub/products/search?fq=productId:4482"
    assert ex.vtex_search_url(base, "x", sku_id="4490") == base + "/api/catalog_system/pub/products/search?fq=skuId:4490"
    assert ex.vtex_search_url(base, "my slug") == base + "/api/catalog_system/pub/products/search/my%20slug/p"
    assert ex.vtex_search_url(base, None) is None
    assert ex.vtex_search_url(base, "x", product_id="44;drop") == base + "/api/catalog_system/pub/products/search/x/p"   # a non-numeric id is never put in the query


def test_documented_shape_product_parses_with_currency_from_the_segments_and_stock_from_the_quantity():
    data = ex.parse_vtex_products(copy.deepcopy(VTEX), VTEX_URL, "BRL")
    assert (data.price, data.original_price, data.currency, data.title) == (349.9, 449.9, "BRL", "Fritadeira Air Fryer 4L Preta")
    assert data.in_stock is True and data.in_stock_known is True and data.sku == "4490"
    assert data.resolution_layer == "L2B_VTEX_CATALOG" and data.price_source == "OFFICIAL_API" and data.identity_verified


def test_an_unavailable_sku_carries_no_selling_price_and_a_chosen_sku_is_honoured():
    sold_out = ex.parse_vtex_products(copy.deepcopy(VTEX), VTEX_URL + "?skuId=4491", "BRL")
    assert sold_out.price is None and sold_out.in_stock is False and sold_out.in_stock_known is True
    only_sold_out = copy.deepcopy(VTEX)
    only_sold_out[0]["items"] = only_sold_out[0]["items"][1:]
    assert ex.parse_vtex_products(only_sold_out, VTEX_URL, "BRL").price is None


def test_vtex_identity_currency_and_unstated_stock_rules():
    other = copy.deepcopy(VTEX)
    other[0]["linkText"] = "outra-coisa"
    assert ex.parse_vtex_products(other, VTEX_URL, "BRL") is None                       # identity: response slug != URL slug
    assert ex.parse_vtex_products(other, VTEX_URL, "BRL", product_id="4482").title      # ...unless the search was by that product id
    assert ex.parse_vtex_products(copy.deepcopy(VTEX), VTEX_URL, None) is None           # no stated currency: not a price
    assert ex.parse_vtex_products(copy.deepcopy(VTEX), VTEX_URL, "brl") is None
    silent = copy.deepcopy(VTEX)
    offer = silent[0]["items"][0]["sellers"][0]["commertialOffer"]
    del offer["AvailableQuantity"], offer["IsAvailable"]
    data = ex.parse_vtex_products(silent, VTEX_URL, "BRL")
    assert data.price == 349.9 and data.in_stock_known is False                           # stock only when stated
    zero = copy.deepcopy(VTEX)
    zero[0]["items"][0]["sellers"][0]["commertialOffer"]["Price"] = 0
    assert ex.parse_vtex_products(zero, VTEX_URL, "BRL") is None
    assert ex.parse_vtex_products({"error": "x"}, VTEX_URL, "BRL") is None and ex.parse_vtex_products([], VTEX_URL, "BRL") is None


def test_segments_currency_is_taken_only_when_it_is_an_iso_code():
    assert ex.parse_vtex_segments({"currencyCode": "BRL", "currencySymbol": "R$"}) == "BRL"
    assert ex.parse_vtex_segments({"currencySymbol": "R$"}) is None and ex.parse_vtex_segments({"currencyCode": "R$"}) is None and ex.parse_vtex_segments(None) is None


# ── the network wrapper: refusals give None, hosts come from the store's own page ───────────────────────────────────────────────

class _Resp:
    def __init__(self, status, body):
        self.status_code, self.text = status, body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class _FakeSession:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _patch_http(monkeypatch, routes):
    calls = []

    async def fake_get(session, url, **kwargs):
        calls.append((url, kwargs.get("allow_redirects")))
        for prefix, resp in routes.items():
            if url.startswith(prefix):
                return resp
        return _Resp(404, "not found")

    monkeypatch.setattr(ex, "AsyncSession", _FakeSession)
    monkeypatch.setattr(ex, "get_with_retry", fake_get)
    ex._absent.clear()
    return calls


def test_vtex_tries_the_stores_own_host_first_and_reads_currency_from_its_segments(monkeypatch):
    calls = _patch_http(monkeypatch, {
        "https://www.exemplo.com.br/api/catalog_system/pub/products/search": _Resp(200, VTEX),
        "https://www.exemplo.com.br/api/segments": _Resp(200, {"currencyCode": "BRL"}),
    })
    page = '<link href="https://exemplo.vtexcommercestable.com.br/x">'
    data = asyncio.run(ex.PlatformApisExtra.try_resolve(VTEX_URL, page))
    assert data.price == 349.9 and data.currency == "BRL"
    assert all(url.startswith("https://www.exemplo.com.br/") for url, _ in calls) and all(redirects is False for _, redirects in calls)


def test_vtex_falls_back_to_the_platform_host_only_for_the_account_the_page_states(monkeypatch):
    calls = _patch_http(monkeypatch, {
        "https://exemplo.vtexcommercestable.com.br/api/catalog_system/pub/products/search": _Resp(200, VTEX),
        "https://exemplo.vtexcommercestable.com.br/api/segments": _Resp(200, {"currencyCode": "BRL"}),
    })
    page = '<link href="https://exemplo.vtexcommercestable.com.br/x">'
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(VTEX_URL, page)).price == 349.9
    assert [u.split("/api")[0] for u, _ in calls] == ["https://www.exemplo.com.br", "https://exemplo.vtexcommercestable.com.br", "https://exemplo.vtexcommercestable.com.br"]
    calls.clear()
    ex._absent.clear()
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(VTEX_URL, "<html>no account stated</html>")) is None       # no account in the page: no platform-host guess
    assert all("vtexcommercestable" not in u for u, _ in calls)


def test_a_refusal_or_an_html_answer_gives_none_and_is_not_asked_again_for_an_hour(monkeypatch):
    calls = _patch_http(monkeypatch, {"https://www.exemplo.com.br/api/catalog_system": _Resp(403, "<html>denied</html>")})
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(VTEX_URL, "")) is None
    n = len(calls)
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(VTEX_URL, "")) is None
    assert len(calls) == n


def test_myshopify_is_used_only_with_a_declared_shop_does_not_follow_redirects_and_treats_a_redirect_as_absent(monkeypatch):
    calls = _patch_http(monkeypatch, {
        "https://ugreen-brandsite.myshopify.com/products/cc-moonrise.js": _Resp(200, MOONRISE),
        "https://ugreen-brandsite.myshopify.com/cart.js": _Resp(200, {"currency": "USD"}),
    })
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(SHOPIFY_URL, "")) is None and calls == []                       # no declaration: nothing is requested
    data = asyncio.run(ex.PlatformApisExtra.try_resolve(SHOPIFY_URL, UGREEN_PAGE))
    assert data.price == 25.0 and data.resolution_layer == "L2B_SHOPIFY_MYSHOPIFY_JS"
    assert all(redirects is False and url.startswith("https://ugreen-brandsite.myshopify.com/") for url, redirects in calls)
    _patch_http(monkeypatch, {"https://ugreen-brandsite.myshopify.com/products": _Resp(301, "")})
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(SHOPIFY_URL, UGREEN_PAGE)) is None
    assert "myshopify:ugreen-brandsite.myshopify.com" in ex._absent


def test_a_store_already_on_its_myshopify_host_is_not_asked_twice(monkeypatch):
    calls = _patch_http(monkeypatch, {})
    url = "https://ugreen-brandsite.myshopify.com/products/cc-moonrise"
    assert asyncio.run(ex.PlatformApisExtra.try_resolve(url, UGREEN_PAGE)) is None and calls == []
