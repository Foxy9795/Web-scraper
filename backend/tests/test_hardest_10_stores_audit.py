import pytest
from app.scraper.stores import get_parser_for_url
from app.scraper.cascade import HARD_ANTI_BOT_DOMAINS
from app.scraper.base_parser import ScrapedData


def test_top_10_hardest_stores_registered():
    """
    Verifies that all 10 of the most aggressively protected e-commerce stores in the world
    are registered in HARD_ANTI_BOT_DOMAINS and have dedicated store parsers.
    """
    hardest_stores = [
        ("https://www.newegg.com/p/N82E16820232866", "newegg.com"),
        ("https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111", "nike.com"),
        ("https://www.bestbuy.com/site/apple-airpods-pro-2nd-generation/6447382.p", "bestbuy.com"),
        ("https://www.target.com/p/apple-airpods-pro-2nd-generation/-/A-85978612", "target.com"),
        ("https://www.walmart.com/ip/Apple-AirPods-Pro-2nd-Generation/1897284451", "walmart.com"),
        ("https://www.amazon.com/dp/B0D1XD1ZV3", "amazon.com"),
        ("https://www.amazon.in/dp/B0D1XD1ZV3", "amazon.in"),
        ("https://www.costco.com/apple-airpods-pro-2nd-generation.product.100985420.html", "costco.com"),
        ("https://www.bhphotovideo.com/c/product/1729344-REG/apple_mqd83am_a_airpods_pro_2nd_generation.html", "bhphotovideo.com"),
        ("https://www.flipkart.com/apple-airpods-pro-2nd-generation/p/itm12345", "flipkart.com"),
        ("https://www.croma.com/apple-airpods-pro-2nd-generation/p/262590", "croma.com"),
    ]

    for url, domain in hardest_stores:
        # 1. Verify Domain is in HARD_ANTI_BOT_DOMAINS (enforces L2 TLS impersonation / L4 Stealth)
        assert domain in HARD_ANTI_BOT_DOMAINS, f"{domain} should be in HARD_ANTI_BOT_DOMAINS"

        # 2. Verify dedicated parser resolution
        parser = get_parser_for_url(url)
        assert parser is not None, f"Parser not found for {domain}"
        assert parser.domain == domain, f"Parser domain mismatch: expected {domain}, got {parser.domain}"


def test_newegg_dedicated_parser_html_extraction():
    """
    Verifies Newegg parser against real-world DOM structure (buybox, current price, was price, images, stock).
    """
    sample_newegg_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>G.SKILL Ripjaws V Series 32GB DDR4 RAM - Newegg.com</title>
        <meta property="og:title" content="G.SKILL Ripjaws V Series 32GB (2 x 16GB) 288-Pin PC RAM DDR4 3200 - Newegg.com" />
        <meta property="og:image" content="https://c1.neweggimages.com/productimage/nb640/20-232-090-01.jpg" />
    </head>
    <body>
        <h1 class="product-title">G.SKILL Ripjaws V Series 32GB (2 x 16GB) DDR4 3200 CL16 Desktop Memory</h1>
        <div class="product-pane">
            <li class="price-was"><span class="price-was-data">$69.99</span></li>
            <li class="price-current">
                <span class="price-current-label"></span>
                $<strong>54</strong><sup>.99</sup>
            </li>
            <div class="product-inventory">In Stock. Ships from USA.</div>
        </div>
        <img class="mainSlide_img" src="https://c1.neweggimages.com/productimage/nb640/20-232-090-01.jpg" />
    </body>
    </html>
    """

    parser = get_parser_for_url("https://www.newegg.com/g-skill-32gb-288-pin-ddr4-sdram/p/N82E16820232090")
    scraped = parser.parse(sample_newegg_html, "https://www.newegg.com/g-skill-32gb-288-pin-ddr4-sdram/p/N82E16820232090")

    assert scraped is not None
    assert "G.SKILL Ripjaws" in scraped.title
    assert scraped.price == 54.99
    assert scraped.original_price == 69.99
    assert scraped.currency == "USD"
    assert "20-232-090-02.jpg" in scraped.image_url or "20-232-090-01.jpg" in scraped.image_url

