import pytest
from app.scraper.stores.amazon_us import AmazonUSParser
from app.scraper.stores.amazon_in import AmazonINParser
from app.scraper.stores.walmart import WalmartParser
from app.scraper.stores.target import TargetParser
from app.scraper.stores.bestbuy import BestBuyParser
from app.scraper.stores.nike import NikeParser
from app.scraper.stores.flipkart import FlipkartParser
from app.scraper.stores.newegg import NeweggParser


def test_amazon_us_parser_json_ld():
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Product",
          "name": "Wireless Noise Cancelling Headphones",
          "image": "https://m.media-amazon.com/images/I/71o8Q5XJS5L._AC_SL1500_.jpg",
          "offers": {
            "@type": "Offer",
            "price": "349.99",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock"
          },
          "aggregateRating": {
            "@type": "AggregateRating",
            "ratingValue": "4.6",
            "reviewCount": "2450"
          }
        }
        </script>
      </head>
      <body></body>
    </html>
    """
    parser = AmazonUSParser()
    data = parser.parse(html, "https://www.amazon.com/dp/B08XYZ1234")
    assert data is not None
    assert data.title == "Wireless Noise Cancelling Headphones"
    assert data.price == 349.99
    assert data.currency == "USD"
    assert data.in_stock is True
    assert data.rating == 4.6
    assert data.review_count == 2450


def test_amazon_us_parser_css_dom():
    html = """
    <html>
      <body>
        <span id="productTitle">Mechanical Gaming Keyboard RGB</span>
        <div id="corePriceDisplay_desktop_feature_div">
          <span class="apexPriceToPay"><span class="a-offscreen">$129.99</span></span>
          <span class="a-price a-text-price"><span class="a-offscreen">$159.99</span></span>
        </div>
        <img id="landingImage" src="https://images-amazon.com/images/I/61k._AC_UL320_.jpg" />
        <span id="acrCustomerReviewText">890 ratings</span>
      </body>
    </html>
    """
    parser = AmazonUSParser()
    data = parser.parse(html, "https://www.amazon.com/dp/B09ABC5678")
    assert data is not None
    assert data.title == "Mechanical Gaming Keyboard RGB"
    assert data.price == 129.99
    assert data.original_price == 159.99
    assert data.review_count == 890
    # Confirm CDN dimension stripping upgrade
    assert "._AC_UL320_." not in data.image_url


def test_amazon_in_parser_currency():
    html = """
    <html>
      <body>
        <span id="productTitle">Smart Fitness Tracker Watch</span>
        <div id="corePriceDisplay_desktop_feature_div">
          <span class="apexPriceToPay"><span class="a-offscreen">₹4,999.00</span></span>
        </div>
      </body>
    </html>
    """
    parser = AmazonINParser()
    data = parser.parse(html, "https://www.amazon.in/dp/B08IN9999")
    assert data is not None
    assert data.title == "Smart Fitness Tracker Watch"
    assert data.price == 4999.00
    assert data.currency == "INR"


def test_walmart_parser():
    html = """
    <html>
      <body>
        <h1 id="main-title">4K Ultra HD Smart Television 55-inch</h1>
        <span itemprop="price">$398.00</span>
        <img data-testid="hero-image" src="https://i5.walmartimages.com/asr/tv_image.jpg?odnHeight=100&odnWidth=100" />
      </body>
    </html>
    """
    parser = WalmartParser()
    data = parser.parse(html, "https://www.walmart.com/ip/123456")
    assert data is not None
    assert data.title == "4K Ultra HD Smart Television 55-inch"
    assert data.price == 398.00
    assert data.currency == "USD"


def test_flipkart_parser():
    html = """
    <html>
      <body>
        <span class="B_NuCI">True Wireless Stereo Earbuds Bluetooth 5.3</span>
        <div class="_30jeq3 _16Jk6d">₹1,299</div>
        <div class="_3I9_wc _2p6lqe">₹2,999</div>
        <img class="_396cs4 _2amPTt" src="https://rukminim1.flixcart.com/image/128/128/earbuds.jpg" />
      </body>
    </html>
    """
    parser = FlipkartParser()
    data = parser.parse(html, "https://www.flipkart.com/earbuds/p/itm123")
    assert data is not None
    assert data.title == "True Wireless Stereo Earbuds Bluetooth 5.3"
    assert data.price == 1299.00
    assert data.original_price == 2999.00
    assert data.currency == "INR"


def test_nike_parser():
    html = """
    <html>
      <body>
        <h1 id="pdp_product_title">Running Athletic Shoes</h1>
        <div data-test="product-price">$140.00</div>
        <img data-test="product-image" src="https://static.nike.com/a/images/t_PDP_1280/shoe.jpg" />
      </body>
    </html>
    """
    parser = NikeParser()
    data = parser.parse(html, "https://www.nike.com/t/running-shoe/123")
    assert data is not None
    assert data.title == "Running Athletic Shoes"
    assert data.price == 140.00
    assert data.currency == "USD"


def test_target_parser_in_stock_and_out_of_stock():
    # 1. In Stock
    in_stock_html = """
    <html>
      <body>
        <h1 data-test="product-title">Target Smart Blender 1000W</h1>
        <span data-test="product-price">$79.99</span>
        <span data-test="regular-price">$99.99</span>
        <img data-test="product-image" src="https://target.scene7.com/is/image/Target/GUEST_123" />
      </body>
    </html>
    """
    parser = TargetParser()
    data = parser.parse(in_stock_html, "https://www.target.com/p/blender/-/A-12345")
    assert data is not None
    assert data.title == "Target Smart Blender 1000W"
    assert data.price == 79.99
    assert data.original_price == 99.99
    assert data.in_stock is True

    # 2. Out of Stock
    out_of_stock_html = """
    <html>
      <body>
        <h1 data-test="product-title">Target Limited Gaming Console</h1>
        <span data-test="product-price">$499.99</span>
        <div data-test="outOfStockLabel">Temporarily out of stock</div>
      </body>
    </html>
    """
    data_oos = parser.parse(out_of_stock_html, "https://www.target.com/p/console/-/A-67890")
    assert data_oos is not None
    assert data_oos.in_stock is False


def test_newegg_parser_split_pricing_and_stock():
    html = """
    <html>
      <body>
        <h1 class="product-title">V-COLOR Manta XSky DDR5 32GB 6000MHz</h1>
        <div class="product-pane">
          <li class="price-current">
            <strong>409</strong><sup>.99</sup>
          </li>
          <span class="price-was">$474.31</span>
        </div>
        <img class="product-view-img-original" src="https://c1.neweggimages.com/productimage/RAM.jpg" />
      </body>
    </html>
    """
    from app.scraper.parsers.newegg import NeweggParser as NeweggDirectParser
    parser = NeweggDirectParser()
    data = parser.parse(html, "https://www.newegg.com/p/0RN-00MB-000T5")
    assert data is not None
    assert "V-COLOR" in data.title
    assert data.price == 409.99
    assert data.original_price == 474.31
    assert data.in_stock is True

