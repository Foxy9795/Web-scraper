import pytest
from bs4 import BeautifulSoup
from app.scraper.stores.amazon_us import AmazonUSParser
from app.scraper.parsers.amazon_us import AmazonUSParser as LegacyAmazonUSParser
from app.scraper.parsers.amazon_in import AmazonINParser as LegacyAmazonINParser
from app.scraper.cascade import ScraperCascade
from app.services.store_registry import is_genuine_product_pdp_url, infer_verticals_from_product, StoreVertical


def test_amazon_currently_unavailable_detected_as_oos():
    """Verify that an Amazon page with 'Currently unavailable' and no buybox returns in_stock=False and price=None."""
    html = """
    <html>
    <head><title>Echo Dot (3rd Gen) - Smart speaker with Alexa</title></head>
    <body>
        <div id="nav-belt">
            <a href="/under-10">Toys & Games Under $10</a>
        </div>
        <span id="productTitle">Echo Dot (3rd Gen) - Smart speaker with Alexa</span>
        <div id="availability">
            <span class="a-color-price">Currently unavailable. We don't know when or if this item will be back in stock.</span>
        </div>
        <div id="outOfStock_feature_div"></div>
    </body>
    </html>
    """
    parser = AmazonUSParser()
    data = parser.parse(html, "https://www.amazon.com/dp/B07FZ8S74R")
    assert data is not None
    assert data.in_stock is False
    assert data.price is None
    assert "Echo Dot" in data.title


@pytest.mark.asyncio
async def test_amazon_germany_derzeit_nicht_verfuegbar_detected_as_oos():
    """Verify Amazon Germany with 'Derzeit nicht verfügbar' returns in_stock=False and price=None without extracting trade-in promo prices."""
    from app.scraper.all_850_stores import scrape_dedicated_store_pdp
    html = """
    <html>
    <head><title>Echo Dot (3. Gen.) - Smarter Lautsprecher mit Alexa</title></head>
    <body>
        <span id="productTitle">Echo Dot (3. Gen.) - Smarter Lautsprecher mit Alexa, Anthrazit</span>
        <div id="availability">
            <span class="a-size-medium a-color-price">Derzeit nicht verf\u00fcgbar.</span>
            <span>Ob und wann dieser Artikel wieder vorr\u00e4tig sein wird, ist unbekannt.</span>
        </div>
        <div class="price">Sparen Sie 20% mit Trade-In</div>
    </body>
    </html>
    """
    data = await scrape_dedicated_store_pdp(html, "https://www.amazon.de/-/en/Echo-Dot-3rd-Gen-Charcoal/dp/B07PHPXHQS")
    assert data is not None
    assert data.in_stock is False
    assert data.price is None
    assert "Echo Dot" in data.title


def test_amazon_germany_store_parser_oos():
    """Verify Amazon parser recognizes German unavailability text and clears prices."""
    html = """
    <html>
    <body>
        <span id="productTitle">Echo Dot (3. Gen.)</span>
        <div id="availability">
            <span>Derzeit nicht verf\u00fcgbar.</span>
        </div>
        <div class="price">$20.00 Trade-in Bonus</div>
    </body>
    </html>
    """
    parser = AmazonUSParser()
    data = parser.parse(html, "https://www.amazon.de/dp/B07PHPXHQS")
    assert data is not None
    assert data.in_stock is False
    assert data.price is None


def test_amazon_international_unshippable_no_buybox_detected_as_oos():
    """Amazon showing an international delivery restriction without a buybox records ships_to_location=False and leaves stock unknown (not out of stock)."""
    html = """
    <html>
    <head><title>Echo Dot (3rd Gen) - Smart speaker with Alexa</title></head>
    <body>
        <div id="nav-belt">
            <a href="/deals">Deals under $15</a>
        </div>
        <span id="productTitle">Echo Dot (3rd Gen) - Smart speaker with Alexa</span>
        <div id="availability">
            <span>This item cannot be shipped to your selected delivery location. Please choose a different delivery location.</span>
        </div>
        <div id="outOfStock_feature_div"></div>
    </body>
    </html>
    """
    parser = AmazonUSParser()
    data = parser.parse(html, "https://www.amazon.com/dp/B07FZ8S74R")
    assert data is not None
    # "cannot be shipped to your selected delivery location" is about the place the page was rendered for: stock stays unknown, the location fact is recorded
    assert data.in_stock_known is False and data.ships_to_location is False
    assert data.price is None


def test_legacy_amazon_parsers_oos_handling():
    """Verify that legacy amazon_us and amazon_in parsers do not abort with None before checking availability."""
    html = """
    <html>
    <body>
        <span id="productTitle">Echo Dot (3rd Gen)</span>
        <div id="availability">
            <span>Currently unavailable. We don't know when or if this item will be back in stock.</span>
        </div>
    </body>
    </html>
    """
    us_parser = LegacyAmazonUSParser()
    us_data = us_parser.parse(html, "https://www.amazon.com/dp/B07FZ8S74R")
    assert us_data is not None
    assert us_data.in_stock is False
    assert us_data.price is None

    in_parser = LegacyAmazonINParser()
    in_data = in_parser.parse(html, "https://www.amazon.in/dp/B07FZ8S74R")
    assert in_data is not None
    assert in_data.in_stock is False
    assert in_data.price is None


def test_cascade_rendered_dom_price_fallback_rejects_free_text_regex():
    """Verify that _parse_rendered_dom_for_price NEVER extracts random promotional text as product price."""
    html = """
    <html>
    <body>
        <h1>Echo Dot (3rd Gen) Smart Speaker</h1>
        <div class="nav-bar">Shop items under $10 today! Trade-in and get $25 off!</div>
        <div class="footer">Minimum order $35 for free shipping</div>
        <div id="availability">Currently unavailable</div>
    </body>
    </html>
    """
    soup = BeautifulSoup(html, "lxml")
    cascade = ScraperCascade()
    data = cascade._parse_rendered_dom_for_price(soup, "amazon.com")
    if data:
        assert data.price is None
        assert data.in_stock is False


def test_is_genuine_product_pdp_url_filters_search_pages():
    """Verify PDP URL validator strictly accepts authentic PDPs and rejects search/category query URLs."""
    assert not is_genuine_product_pdp_url("https://www.amazon.com/s?k=echo+dot+3rd+gen")
    assert not is_genuine_product_pdp_url("https://www.walmart.com/search?q=echo+dot")
    assert not is_genuine_product_pdp_url("https://www.target.com/s?searchTerm=echo+dot")
    assert not is_genuine_product_pdp_url("https://www.bestbuy.com/site/searchpage.jsp?st=echo+dot")
    assert not is_genuine_product_pdp_url("https://www.newegg.com/p/pl?d=echo+dot")
    assert not is_genuine_product_pdp_url("https://www.ebay.com/sch/i.html?_nkw=echo+dot")
    assert not is_genuine_product_pdp_url("https://store.example.com/collections/all")
    assert not is_genuine_product_pdp_url("https://store.example.com/search?query=speaker")

    assert is_genuine_product_pdp_url("https://www.amazon.com/dp/B07FZ8S74R")
    assert is_genuine_product_pdp_url("https://www.amazon.com/Echo-Dot-3rd-Gen/dp/B07FZ8S74R")
    assert is_genuine_product_pdp_url("https://www.walmart.com/ip/Echo-Dot-3rd-Gen/2835618394")
    assert is_genuine_product_pdp_url("https://www.target.com/p/echo-dot-3rd-gen/-/A-82345678")
    assert is_genuine_product_pdp_url("https://www.bestbuy.com/site/echo-dot-3rd-gen-smart-speaker/6500123.p")
    assert is_genuine_product_pdp_url("https://www.newegg.com/p/N82E16819113793")
    assert is_genuine_product_pdp_url("https://www.bhphotovideo.com/c/product/1667800-REG/sony_camera.html")
    assert is_genuine_product_pdp_url("https://www.ebay.com/itm/123456789012")


def test_infer_verticals_for_smart_speakers():
    """Verify that smart speakers (Echo Dot, Alexa) infer electronics and audio verticals."""
    verticals = infer_verticals_from_product("Amazon Echo Dot (3rd Gen)", "General", "Amazon")
    assert StoreVertical.HYPERMARKET in verticals
    assert StoreVertical.ELECTRONICS_COMPUTING in verticals
    assert StoreVertical.AUDIO_PHOTO in verticals


@pytest.mark.asyncio
async def test_currys_email_me_when_in_stock_detected_as_oos():
    """Verify that Currys UK with 'Out of stock. Email me when it's back in stock.' returns in_stock=False and price=None."""
    from app.scraper.stores.currys import CurrysParser
    from app.scraper.all_850_stores import scrape_dedicated_store_pdp

    html = """
    <html>
    <head><title>SONY a7 IV Mirrorless Camera with 28-70 mm f/3.5-5.6 Lens - Currys</title></head>
    <body>
        <h1 class="product-title">SONY a7 IV Mirrorless Camera with 28-70 mm f/3.5-5.6 Lens</h1>
        <div class="product-price">
            <span class="current-price">£2,149.00</span>
        </div>
        <div class="email-me-when-back">
            <div class="notification-box">
                <span>Out of stock. Email me when it's back in stock.</span>
            </div>
            <div class="email-form">
                <span>Email me when available</span>
                <input type="email" placeholder="Email address" />
                <button type="submit" data-automation="email-me-when-back">Email me when in stock</button>
            </div>
        </div>
    </body>
    </html>
    """
    # 1. Test dedicated CurrysParser
    parser = CurrysParser()
    data = parser.parse(html, "https://www.currys.co.uk/products/sony-a7-iv-mirrorless-camera-with-2870-mm-f3.55.6-lens-10234110.html")
    assert data is not None
    assert data.in_stock is False
    assert data.price is None

    # 2. Test universal dispatcher scrape_dedicated_store_pdp
    scraped = await scrape_dedicated_store_pdp(
        html,
        "https://www.currys.co.uk/products/sony-a7-iv-mirrorless-camera-with-2870-mm-f3.55.6-lens-10234110.html",
        target_title="SONY a7 IV Mirrorless Camera",
        target_brand="Sony"
    )
    assert scraped is not None
    assert scraped.in_stock is False
    assert scraped.price is None


@pytest.mark.asyncio
async def test_amazon_india_consider_these_available_items_carousel_rejection():
    """
    Forensic Regression: Verify that when the Sony Alpha 7 IV is out of stock on Amazon India,
    the upsell carousel ('Consider these available items: Sony Alpha ILCE-7M5 ... ₹2,40,990.00')
    is completely rejected and does NOT contaminate the product price.
    """
    from app.scraper.stores.amazon_in import AmazonINParser
    from app.scraper.parsers.amazon_in import AmazonINParser as LegacyAmazonINParser
    from app.scraper.all_850_stores import scrape_dedicated_store_pdp

    html = """
    <html>
    <head><title>Sony Alpha 7 IV Full-frame Mirrorless Interchangeable Lens Camera, Body Only, Black : Amazon.in</title></head>
    <body>
        <!-- Top Upsell Carousel: Sony Alpha ILCE-7M5 at ₹2,40,990.00 -->
        <div id="sims-consolidated-1_feature_div" class="sims-consolidated-1">
            <div class="a-carousel-container" id="anonCarousel1">
                <h2>Consider these available items</h2>
                <div class="a-carousel-viewport">
                    <ol class="a-carousel">
                        <li class="a-carousel-card">
                            <span class="a-truncate-cut">Sony Alpha ILCE-7M5 Full-Frame High Resolution 33 MP Camera</span>
                            <span class="a-price" data-a-size="l" data-a-color="base">
                                <span class="a-offscreen">₹2,40,990.00</span>
                                <span aria-hidden="true"><span class="a-price-symbol">₹</span><span class="a-price-whole">2,40,990</span></span>
                            </span>
                        </li>
                    </ol>
                </div>
            </div>
        </div>

        <!-- Main Product Section: Sony Alpha 7 IV (OUT OF STOCK) -->
        <div id="ppd">
            <div id="centerCol">
                <span id="productTitle">Sony Alpha 7 IV Full-frame Mirrorless Interchangeable Lens Camera,Body Only , Black</span>
                <div id="availability">
                    <span class="a-color-price a-text-bold">Currently unavailable.</span>
                    <span>We don't know when or if this item will be back in stock.</span>
                </div>
            </div>
            <div id="desktop_buybox">
                <div id="outOfStock">
                    <span class="a-color-price">Currently unavailable.</span>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    # 1. Test stores/amazon_in.py
    parser = AmazonINParser()
    data = parser.parse(html, "https://www.amazon.in/Sony-Full-frame-Mirrorless-Interchangeable-Camera/dp/B09JZT6YK5")
    assert data is not None
    assert data.in_stock is False
    assert data.price is None

    # 2. Test parsers/amazon_in.py
    legacy_parser = LegacyAmazonINParser()
    leg_data = legacy_parser.parse(html, "https://www.amazon.in/Sony-Full-frame-Mirrorless-Interchangeable-Camera/dp/B09JZT6YK5")
    assert leg_data is not None
    assert leg_data.in_stock is False
    assert leg_data.price is None

    # 3. Test all_850_stores scrape_dedicated_store_pdp
    scraped = await scrape_dedicated_store_pdp(
        html,
        "https://www.amazon.in/Sony-Full-frame-Mirrorless-Interchangeable-Camera/dp/B09JZT6YK5",
        target_title="Sony Alpha 7 IV Full-frame Mirrorless Interchangeable Lens Camera",
        target_brand="Sony"
    )
    assert scraped is not None
    assert scraped.in_stock is False
    assert scraped.price is None


def test_amazon_in_stock_authentic_buybox_price():
    """Verify that in-stock Amazon India listings extract authentic buybox prices correctly."""
    from app.scraper.stores.amazon_in import AmazonINParser

    html = """
    <html>
    <head><title>Sony Alpha 7 IV - Amazon.in</title></head>
    <body>
        <div id="ppd">
            <div id="centerCol">
                <span id="productTitle">Sony Alpha 7 IV Full-frame Mirrorless Interchangeable Lens Camera</span>
                <div id="corePriceDisplay_desktop_feature_div">
                    <span class="priceToPay">
                        <span class="a-offscreen">₹1,99,990.00</span>
                    </span>
                </div>
                <div id="availability">
                    <span class="a-color-success">In stock</span>
                </div>
            </div>
            <div id="desktop_buybox">
                <input id="add-to-cart-button" type="submit" value="Add to Cart" />
            </div>
        </div>
    </body>
    </html>
    """
    parser = AmazonINParser()
    data = parser.parse(html, "https://www.amazon.in/dp/B09JZT6YK5")
    assert data is not None
    assert data.in_stock is True
    assert data.price == 199990.0
    assert data.currency == "INR"

