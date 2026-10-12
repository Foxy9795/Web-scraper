"""The wall fingerprinter recognises each vendor's own block page, and the registry uses it to pick the tool to try first."""
import pytest

from app.core.config import settings
from app.scraper import browser_tools as bt
from app.scraper import wall_vendor as wv


@pytest.mark.parametrize("body,vendor", [
    ("<title>Access Denied</title>You don't have permission to access \"http://www.cabelas.com/p/x\" on this server. Reference #18.88a21ab8.1791796425.8fffcbf https://errors.edgesuite.net/18.88a21ab8", wv.AKAMAI),
    ("<html><head><title>Just a moment...</title></head><script>window._cf_chl_opt={}</script>", wv.CLOUDFLARE),
    ("<script src='https://ct.captcha-delivery.com/c.js'></script> datadome", wv.DATADOME),
    ("<div id='px-captcha'></div> Press & Hold to confirm you are a human", wv.PERIMETERX),
    ("Pardon Our Interruption... Incapsula incident ID: 123", wv.IMPERVA),
    ("<html><body><h1>Acme Kettle</h1><p>$39.99</p></body></html>", wv.UNKNOWN),
])
def test_block_pages_are_attributed_to_their_vendor(body, vendor):
    assert wv.detect(body) == vendor


def test_headers_and_cookies_identify_a_vendor_when_the_body_does_not():
    assert wv.detect("", {"Server": "AkamaiGHost"}) == wv.AKAMAI
    assert wv.detect("", {"cf-ray": "8a1b2c3d4e5f-BOM"}) == wv.CLOUDFLARE
    assert wv.detect("", None, ["_abck", "bm_sz"]) == wv.AKAMAI
    assert wv.detect("", None, ["datadome"]) == wv.DATADOME


def test_the_vendor_best_tool_goes_first_after_the_remembered_one(monkeypatch):
    monkeypatch.setattr(bt, "is_available", lambda name: True)
    monkeypatch.setattr(settings, "BROWSER_TOOL_ORDER", "")
    assert bt.ordered("shop.example", vendor="datadome")[0] == "scout"
    assert bt.ordered("shop.example", preferred="botasaurus", vendor="datadome")[0] == "botasaurus"   # what worked on this very domain beats the vendor default
    assert bt.ordered("shop.example", vendor="akamai")[0] == "selenium_driverless"                   # no vendor entry: the measured default order
