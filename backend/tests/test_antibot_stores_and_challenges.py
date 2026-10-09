import pytest
from bs4 import BeautifulSoup
from app.scraper.response_classifier import ResponseClassifier, ResponseCategory
from app.scraper.cascade import (
    is_challenge_page,
    ScraperCascade,
    HARD_ANTI_BOT_DOMAINS,
    STORE_SEARCH_ENDPOINTS,
    STORE_SEARCH_PRICE_SELECTORS,
    STORE_SEARCH_TITLE_SELECTORS,
)
from app.scraper.stores import get_parser_for_url
from app.services.image_resolver import upgrade_cdn_image_url


def test_perimeterx_newegg_challenge_and_parsing():
    """
    Tests PerimeterX challenge detection and valid Newegg PDP parsing.
    """
    # 1. PerimeterX Challenge Page Emitted by Newegg
    px_challenge_html = """
    <html>
      <head><title>Access to this page has been denied</title></head>
      <body>
        <script src="https://client.perimeterx.net/PXhd12345/main.min.js"></script>
        <div id="px-captcha">Please verify you are a human</div>
        <p>Access Denied by PerimeterX Security</p>
      </body>
    </html>
    """
    res_px = ResponseClassifier.classify(403, px_challenge_html, url="https://www.newegg.com/p/N82E16814137788")
    assert res_px.category == ResponseCategory.CAPTCHA_CHALLENGE
    assert res_px.challenge_type == "PERIMETERX"
    assert is_challenge_page(px_challenge_html, 403) is True

    # 2. Valid Newegg PDP Extraction (JSON-LD + High-Res Image)
    newegg_valid_html = """
    <html>
      <head>
        <meta property="og:title" content="MSI Gaming GeForce RTX 4070 SUPER 12GB GDDR6X PCI Express 4.0">
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Product",
          "name": "MSI Gaming GeForce RTX 4070 SUPER 12GB",
          "image": "https://c1.neweggimages.com/ProductImage/14-137-788-01.jpg",
          "sku": "N82E16814137788",
          "offers": {
            "@type": "Offer",
            "price": "599.99",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock"
          }
        }
        </script>
      </head>
      <body>
        <h1 class="product-title">MSI Gaming GeForce RTX 4070 SUPER 12GB</h1>
        <div class="price-current"><strong>$599</strong><sup>.99</sup></div>
      </body>
    </html>
    """
    res_valid = ResponseClassifier.classify(200, newegg_valid_html, url="https://www.newegg.com/p/N82E16814137788")
    assert res_valid.category == ResponseCategory.VALID_PRODUCT_PAGE

    parser = get_parser_for_url("https://www.newegg.com/p/N82E16814137788")
    data = parser.parse(newegg_valid_html, "https://www.newegg.com/p/N82E16814137788")
    assert data is not None
    assert data.price == 599.99
    assert "productimage" in data.image_url.lower() or "14-137-788-01.jpg" in data.image_url



def test_akamai_bestbuy_challenge_and_parsing():
    """
    Tests Akamai Bot Manager detection and valid Best Buy PDP parsing.
    """
    # 1. Akamai Bot Manager Block Page Emitted by Best Buy
    akamai_block_html = """
    <HTML><HEAD>
    <TITLE>Access Denied</TITLE>
    </HEAD><BODY>
    <H1>Access Denied</H1>
    You don't have permission to access "http://www.bestbuy.com/site/sony-wh1000xm5/6505727.p" on this server.<P>
    Reference&#32;&#35;18&#46;12345678&#46;1690000000&#46;1234abcd
    <script src="https://www.bestbuy.com/ak_bmsc/telemetry.js"></script>
    </BODY></HTML>
    """
    res_ak = ResponseClassifier.classify(403, akamai_block_html, url="https://www.bestbuy.com/site/sony/6505727.p")
    assert res_ak.category in (ResponseCategory.CAPTCHA_CHALLENGE, ResponseCategory.SOFT_BLOCK)
    assert is_challenge_page(akamai_block_html, 403) is True

    # 2. Valid Best Buy PDP with Pisces High-Res Image Cleaning
    bestbuy_valid_html = """
    <html>
      <head>
        <meta property="og:title" content="Sony - WH-1000XM5 Wireless Noise-Canceling Over-the-Ear Headphones - Black">
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Product",
          "name": "Sony - WH-1000XM5 Wireless Headphones - Black",
          "image": "https://pisces.bbystatic.com/image2/BestBuy_US/images/products/6505/6505727_sd.jpg;maxHeight=640;maxWidth=550",
          "sku": "6505727",
          "offers": {
            "@type": "Offer",
            "price": "399.99",
            "priceCurrency": "USD",
            "availability": "http://schema.org/InStock"
          }
        }
        </script>
      </head>
      <body>
        <h1>Sony - WH-1000XM5 Wireless Headphones</h1>
        <div class="priceView-hero-price priceView-customer-price">
          <span>$399.99</span>
        </div>
      </body>
    </html>
    """
    res_valid = ResponseClassifier.classify(200, bestbuy_valid_html, url="https://www.bestbuy.com/site/sony/6505727.p")
    assert res_valid.category == ResponseCategory.VALID_PRODUCT_PAGE

    parser = get_parser_for_url("https://www.bestbuy.com/site/sony/6505727.p")
    data = parser.parse(bestbuy_valid_html, "https://www.bestbuy.com/site/sony/6505727.p")
    assert data is not None
    assert data.price == 399.99
    # Pisces parameters upgraded to max studio resolution 1200x1200
    assert "maxHeight=1200" in data.image_url
    assert "maxWidth=1200" in data.image_url



def test_kasada_nike_challenge_and_hydration():
    """
    Tests Kasada anti-bot PoW detection and Nike Next.js hydration parsing.
    """
    # 1. Kasada Interstitial Script Challenge
    kasada_challenge_html = """
    <html>
      <head>
        <script src="/149e9513-01fa-4fb0-aad4-566afd725d1b/2d206a39-8ed7-437e-a3be-2b2e0f0b4934/kpsdk.js"></script>
        <script>window.KASADA_INIT = true;</script>
      </head>
      <body>
        <p>Loading application...</p>
      </body>
    </html>
    """
    res_kasada = ResponseClassifier.classify(200, kasada_challenge_html, url="https://www.nike.com/t/air-jordan-1-low")
    assert res_kasada.category == ResponseCategory.CAPTCHA_CHALLENGE
    assert res_kasada.challenge_type == "KASADA"

    # 2. Nike Hydrated Next.js State with PDP 1728 Image Resolution
    nike_valid_html = """
    <html>
      <body>
        <script id="__NEXT_DATA__" type="application/json">
        {
          "props": {
            "pageProps": {
              "product": {
                "title": "Air Jordan 1 Low Retro",
                "price": 115.00,
                "originalPrice": 130.00,
                "imageUrl": "https://static.nike.com/a/images/w_960,c_limit/f_auto/jordan1.png"
              }
            }
          }
        }
        </script>
      </body>
    </html>
    """
    from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
    scraped = EmbeddedStateExtractor.extract(nike_valid_html, "https://www.nike.com/t/air-jordan-1-low", "nike.com")
    assert scraped is not None
    assert scraped.price == 115.00
    assert scraped.original_price == 130.00
    assert "t_PDP_1728_v1" in scraped.image_url


def test_cloudflare_turnstile_and_datadome():
    """
    Tests Cloudflare Turnstile & DataDome challenge page identification.
    """
    # 1. Cloudflare Turnstile Challenge Page
    cf_turnstile_html = """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Just a moment...</title></head>
    <body>
      <div id="turnstile-wrapper">
        <iframe src="https://challenges.cloudflare.com/cdn-cgi/challenge-platform/h/b/turnstile/if/ov2/av0/rcv0/0/sample"></iframe>
      </div>
    </body>
    </html>
    """
    res_cf = ResponseClassifier.classify(403, cf_turnstile_html)
    assert res_cf.category == ResponseCategory.CAPTCHA_CHALLENGE
    assert res_cf.challenge_type == "CLOUDFLARE_TURNSTILE"

    # 2. DataDome Geo Captcha Delivery Page
    datadome_html = """
    <html>
    <head><title>DataDome Security</title></head>
    <body>
      <script src="https://geo.captcha-delivery.com/captcha/?initialCid=AHrlqAAAA..."></script>
    </body>
    </html>
    """
    res_dd = ResponseClassifier.classify(403, datadome_html)
    assert res_dd.category == ResponseCategory.CAPTCHA_CHALLENGE
    assert res_dd.challenge_type == "DATADOME"


def test_hard_anti_bot_routing_and_selectors():
    """
    Verifies that all protected stores are in hard anti-bot registry and have search selectors.
    """
    target_stores = ["newegg.com", "bestbuy.com", "nike.com", "walmart.com", "target.com", "flipkart.com"]
    for store in target_stores:
        assert store in HARD_ANTI_BOT_DOMAINS, f"{store} missing from HARD_ANTI_BOT_DOMAINS"
        assert store in STORE_SEARCH_ENDPOINTS, f"{store} missing from STORE_SEARCH_ENDPOINTS"
        assert store in STORE_SEARCH_PRICE_SELECTORS, f"{store} missing from STORE_SEARCH_PRICE_SELECTORS"
        assert store in STORE_SEARCH_TITLE_SELECTORS, f"{store} missing from STORE_SEARCH_TITLE_SELECTORS"
