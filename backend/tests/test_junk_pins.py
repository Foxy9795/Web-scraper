"""Addresses the coverage harness must never pick as a store's product page (all seen in the 2026-10-23 measured run)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from measure_store_coverage import non_product_url_reason  # noqa: E402


@pytest.mark.parametrize("url,base,why", [
    ("https://local.biglots.com/ok/yukon/1630-garth-brooks-blvd", "https://www.biglots.com", "subdomain"),
    ("https://www.overstock.com/Linon-Home-Decor,/brand,/results.html?cid=360185&topids=14227297", "https://www.overstock.com", "listing"),
    ("https://www.magazineluiza.com.br/pedido/1507770097784584/subpedido/746c36d6", "https://www.magazineluiza.com.br", "pedido"),
    ("https://coop-ext.sallybeauty.com/vendorCoopform/0212d0fa-5211-482a-9880-b50736fb9c70", "https://www.sallybeauty.com", "subdomain"),
    ("https://www.lazada.com.my/products/lswtest-product-do-not-buylswtest-i3878750477.html", "https://www.lazada.com.my", "placeholder test listing"),
])
def test_junk_addresses_are_not_product_pages(url, base, why):
    reason = non_product_url_reason(url, base)
    assert reason and why in reason


@pytest.mark.parametrize("url,base", [
    ("https://www.bjs.com/product/kitchen-elite-95-qt-digital-air-fryer/3000000000005682247/", "https://www.bjs.com"),
    ("https://www.worten.es/productos/iphone-16-pro-apple-6-3-128-gb-titanio-negro-8155717", "https://www.worten.es"),
    ("https://www.sierra.com/altra-olympus-6-trail-running-shoes-for-women~p~12g38/", "https://www.sierra.com"),
])
def test_real_product_addresses_are_untouched(url, base):
    assert non_product_url_reason(url, base) is None
