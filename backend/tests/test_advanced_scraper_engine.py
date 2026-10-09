from app.scraper.browser_identity import CHROME_TARGET
import pytest
from app.scraper.response_classifier import ResponseClassifier, ResponseCategory
from app.scraper.browser_profiles import get_random_profile, get_profile_by_id, PROFILES
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.session_manager import session_manager
from app.scraper.camoufox_engine import CamoufoxScraperEngine


def test_response_classifier_categories():
    # 1. Cloudflare challenge
    cf_html = "<html><title>Just a moment...</title><body><div id='challenge-platform'></div></body></html>"
    res_cf = ResponseClassifier.classify(503, cf_html)
    assert res_cf.category == ResponseCategory.CAPTCHA_CHALLENGE
    assert res_cf.challenge_type == "CLOUDFLARE_503"

    # 2. DataDome block
    dd_html = "<html><body><script src='https://geo.captcha-delivery.com/captcha/...'></script></body></html>"
    res_dd = ResponseClassifier.classify(403, dd_html)
    assert res_cf.category == ResponseCategory.CAPTCHA_CHALLENGE

    # 3. Not Found
    res_404 = ResponseClassifier.classify(404, "Not Found")
    assert res_404.category == ResponseCategory.NOT_FOUND

    # 4. Rate Limited
    res_429 = ResponseClassifier.classify(429, "Too Many Requests")
    assert res_429.category == ResponseCategory.RATE_LIMITED

    # 5. JS Shell
    shell_html = "<html><head><script src='/bundle.js'></script></head><body><div id='root'></div></body></html>"
    res_shell = ResponseClassifier.classify(200, shell_html)
    assert res_shell.category == ResponseCategory.JS_SHELL

    # 6. Valid Product Page with JSON-LD
    valid_html = """
    <html>
      <head>
        <meta property="og:title" content="Sony WH-1000XM5 Wireless Headphones">
        <script type="application/ld+json">
          {"@type": "Product", "name": "Sony WH-1000XM5", "offers": {"price": "399.99", "priceCurrency": "USD"}}
        </script>
      </head>
      <body>
        <h1>Sony WH-1000XM5</h1>
        <span class="price">$399.99</span>
      </body>
    </html>
    """
    res_valid = ResponseClassifier.classify(200, valid_html)
    assert res_valid.category == ResponseCategory.VALID_PRODUCT_PAGE
    assert res_valid.has_jsonld is True
    assert res_valid.has_price_pattern is True


def test_browser_profiles_consistency():
    profile = get_profile_by_id("chrome_win11")
    assert profile.impersonate_target == CHROME_TARGET
    assert "Windows" in profile.sec_ch_ua_platform
    assert profile.sec_ch_ua_mobile == "?0"
    assert profile.viewport_width == 1920

    headers = profile.get_headers(referer="https://www.google.com")
    assert "User-Agent" in headers
    assert "Sec-Ch-Ua" in headers
    assert "Sec-Fetch-Site" in headers
    assert headers["Referer"] == "https://www.google.com"

    # Mobile profile test
    m_profile = get_profile_by_id("safari_ios")
    assert m_profile.is_mobile is True
    assert m_profile.sec_ch_ua_mobile == "?1"


def test_embedded_state_extractor_next_data():
    next_html = """
    <html>
      <body>
        <script id="__NEXT_DATA__" type="application/json">
          {
            "props": {
              "pageProps": {
                "product": {
                  "title": "Nike Air Zoom Pegasus 40",
                  "price": 129.99,
                  "originalPrice": 140.00,
                  "imageUrl": "https://static.nike.com/a/images/t_PDP_1728_v1/f_auto/pegasus.jpg"
                }
              }
            }
          }
        </script>
      </body>
    </html>
    """
    scraped = EmbeddedStateExtractor.extract(next_html, "https://nike.com/t/pegasus-40", "nike.com")
    assert scraped is not None
    assert scraped.title == "Nike Air Zoom Pegasus 40"
    assert scraped.price == 129.99
    assert scraped.original_price == 140.00
    assert "t_PDP_1728_v1" in scraped.image_url


def test_embedded_state_extractor_shopify_window():
    shopify_html = """
    <html>
      <body>
        <script>
          var meta = {
            "product": {
              "title": "Allbirds Wool Runners",
              "variants": [
                {"price": 11000, "compare_at_price": 12500, "available": true, "sku": "AB-WR-01"}
              ],
              "images": ["https://cdn.shopify.com/s/files/1/products/shoe_small.jpg"]
            }
          };
        </script>
      </body>
    </html>
    """
    scraped = EmbeddedStateExtractor.extract(shopify_html, "https://allbirds.com/products/wool-runner", "allbirds.com")
    assert scraped is not None
    assert scraped.title == "Allbirds Wool Runners"
    assert scraped.price == 110.00
    assert scraped.original_price == 125.00
    assert scraped.sku == "AB-WR-01"
    # Legacy "_master" suffixes 404 on modern Shopify CDNs, so the size suffix is stripped instead of upgraded.
    assert scraped.image_url == "https://cdn.shopify.com/s/files/1/products/shoe.jpg"


def test_session_manager_strategy_recording():
    session_manager.record_strategy_success("newegg.com", "L2_CURL_CFFI", 450)
    layer = session_manager.get_preferred_layer("newegg.com")
    assert layer == "L2_CURL_CFFI"

    session_manager.store_cookies("target.com", {"visitorId": "12345"})
    cookies = session_manager.get_cookies("target.com")
    assert cookies.get("visitorId") == "12345"


def test_expanded_response_classifier_states():
    # 1. Geo block
    geo_html = "<html><body><h1>Access Restricted</h1><p>This item is not available in your country/region.</p></body></html>"
    res_geo = ResponseClassifier.classify(200, geo_html)
    assert res_geo.category == ResponseCategory.GEO_BLOCK

    # 2. Product Removed / Discontinued
    disc_html = "<html><body><h1>Discontinued</h1><p>This product is no longer available from the manufacturer.</p></body></html>"
    res_disc = ResponseClassifier.classify(200, disc_html)
    assert res_disc.category == ResponseCategory.PRODUCT_REMOVED
    assert res_disc.is_discontinued is True

    # 3. Empty Shell
    res_empty = ResponseClassifier.classify(200, "<html></html>")
    assert res_empty.category == ResponseCategory.EMPTY_SHELL

    # 4. Canonical link extraction
    can_html = "<html><head><link rel='canonical' href='https://example.com/pdp/item-1'/></head><body><h1>Item</h1><span class='price'>$50</span></body></html>"
    res_can = ResponseClassifier.classify(200, can_html)
    assert res_can.canonical_url == "https://example.com/pdp/item-1"


def test_api_replay_engine():
    from app.scraper.api_replay import api_replay_engine
    assert api_replay_engine._is_shopify_url("https://gymshark.com/products/seamless-leggings") is True
    assert api_replay_engine._is_shopify_url("https://amazon.com/dp/B09XS7JWHH") is False

