"""Best Buy Canada, Uniqlo Japan and ASOS first-party APIs: recorded responses, identity by the URL's own id."""
import copy
import json
from pathlib import Path

from app.scraper.official_api_resolvers_intl import (
    asos_product_id, asos_store, bestbuy_ca_sku, parse_asos_search, parse_bestbuy_ca_product, parse_uniqlo_jp, uniqlo_jp_product_id,
)

FIX = Path(__file__).parent / "fixtures" / "official_api"
BBCA = json.loads((FIX / "bestbuyca_product_20152117.json").read_text())
UQ = json.loads((FIX / "uniqlo_jp_E486614-000.json").read_text(encoding="utf-8"))
ASOS = json.loads((FIX / "asos_search_211539956.json").read_text())

BBCA_URL = "https://www.bestbuy.ca/en-ca/product/apple-airpods-5-in-ear-active-noise-cancelling-true-wireless-earbuds/20152117"
UQ_URL = "https://www.uniqlo.com/jp/ja/products/E486614-000/00"
ASOS_URL = "https://www.asos.com/stradivarius/stradivarius-short-sleeve-shirt-with-underbust-seam-in-ecru/prd/211539956"


def test_ids_from_urls():
    assert bestbuy_ca_sku(BBCA_URL) == "20152117"
    assert uniqlo_jp_product_id(UQ_URL) == "E486614-000"
    assert uniqlo_jp_product_id("https://www.uniqlo.com/us/en/products/E486614-000/00") is None
    assert asos_product_id(ASOS_URL) == "211539956" and asos_store(ASOS_URL) == ("COM", "en-GB", "GBP")
    assert asos_store("https://www.asos.com/au/x/prd/211539956") == ("AU", "en-AU", "AUD")


def test_bestbuy_ca_recorded_product():
    d = parse_bestbuy_ca_product(BBCA, "20152117", BBCA_URL)
    assert d.price == 209.99 and d.currency == "CAD" and "AirPods" in d.title and d.identity_verified
    assert d.in_stock_known and d.in_stock
    assert parse_bestbuy_ca_product(BBCA, "99999999", BBCA_URL) is None
    market = copy.deepcopy(BBCA)
    market["isMarketplace"] = True
    assert parse_bestbuy_ca_product(market, "20152117", BBCA_URL) is None


def test_uniqlo_jp_recorded_product():
    d = parse_uniqlo_jp(UQ, "E486614-000", UQ_URL)
    assert d.price == 3990.0 and d.currency == "JPY" and d.title and d.identity_verified
    assert not d.in_stock_known   # the endpoint states no stock
    assert parse_uniqlo_jp(UQ, "E000000-000", UQ_URL) is None


def test_asos_recorded_search_hit_for_its_own_id():
    d = parse_asos_search(ASOS, "211539956", ASOS_URL, "GBP")
    assert d.price == 19.99 and d.currency == "GBP" and "Stradivarius" in d.title and d.identity_verified
    assert parse_asos_search(ASOS, "111111111", ASOS_URL, "GBP") is None
    assert parse_asos_search(ASOS, "211539956", ASOS_URL, "AUD") is None   # a price in another currency is not this store's
