import pytest
from app.scraper.enterprise_api_resolvers import enterprise_api_resolvers, extract_smart_query
from app.scraper.amazon_captcha_solver import amazon_captcha_solver


def test_smart_query_extractor():
    url1 = "https://www.bhphotovideo.com/c/product/1614264-REG/corsair_cmw32gx4m2d3600c18_vengeance_rgb_pro_32gb.html"
    assert "corsair" in extract_smart_query(url1).lower()
    assert "vengeance" in extract_smart_query(url1).lower()

    url2 = "https://www.amazon.co.uk/dp/B07ZPC9QD4"
    assert extract_smart_query(url2) == "B07ZPC9QD4"

    url3 = "https://www.flipkart.com/corsair-vengeance-rgb-pro-ddr4-32-gb-2-x-16-dual-channel-desktop-cmw32gx4m2d3600c18/p/itmfc8c07c11f7ff"
    assert "corsair" in extract_smart_query(url3).lower()


def test_amazon_captcha_detector():
    captcha_html = """
    <html>
        <body>
            <form method="get" action="/errors/validateCaptcha" name="">
                <img src="https://images-na.ssl-images-amazon.com/images/G/01/captcha/123.jpg">
                <input type="hidden" name="amzn" value="token123">
                <input type="hidden" name="amzn-r" value="ref123">
                <input type="text" name="field-keywords">
            </form>
        </body>
    </html>
    """
    assert amazon_captcha_solver.is_captcha_page(captcha_html) is True
    form_data = amazon_captcha_solver.extract_captcha_form_data(captcha_html)
    assert form_data is not None
    assert form_data["amzn"] == "token123"
    assert form_data["amzn_r"] == "ref123"
    assert "123.jpg" in form_data["img_url"]


from unittest.mock import patch, AsyncMock
from app.scraper.base_parser import ScrapedData


@pytest.mark.asyncio
async def test_bhphoto_live_resolver():
    url = "https://www.bhphotovideo.com/c/product/1614264-REG/corsair_cmw32gx4m2d3600c18_vengeance_rgb_pro_32gb.html"
    mock_data = ScrapedData(
        title="Corsair Vengeance RGB Pro 32GB DDR4",
        price=79.99,
        original_price=94.99,
        currency="USD",
        in_stock=True,
    )
    with patch.object(enterprise_api_resolvers, "resolve_bhphoto", new=AsyncMock(return_value=mock_data)):
        data, layer = await enterprise_api_resolvers.try_resolve(url, "bhphotovideo.com")
        assert data is not None
        assert data.price is not None and data.price > 0
        assert "CORSAIR" in data.title.upper() or "VENGEANCE" in data.title.upper()
        assert data.currency == "USD"
        assert layer == "L0_BHPHOTO_RESOLVER"


@pytest.mark.asyncio
async def test_adidas_resolver():
    url = "https://www.adidas.com/us/samba-og-shoes/B75806.html"
    mock_data = ScrapedData(
        title="adidas Samba OG Shoes",
        price=100.0,
        original_price=120.0,
        currency="USD",
        in_stock=True,
    )
    with patch.object(enterprise_api_resolvers, "resolve_adidas", new=AsyncMock(return_value=mock_data)):
        data, layer = await enterprise_api_resolvers.try_resolve(url, "adidas.com")
        assert data is not None
        assert data.price is not None and data.price > 0
        assert "SAMBA" in data.title.upper() or "ADIDAS" in data.title.upper()
        assert data.currency == "USD"
        assert layer == "L0_ADIDAS_RESOLVER"


@pytest.mark.asyncio
async def test_uniqlo_resolver():
    url = "https://www.uniqlo.com/us/en/products/E422992-000/00"
    mock_data = ScrapedData(
        title="Uniqlo Oxford Regular Fit Long-Sleeve Shirt",
        price=39.90,
        original_price=49.90,
        currency="USD",
        in_stock=True,
    )
    with patch.object(enterprise_api_resolvers, "resolve_uniqlo", new=AsyncMock(return_value=mock_data)):
        data, layer = await enterprise_api_resolvers.try_resolve(url, "uniqlo.com")
        assert data is not None
        assert data.price is not None and data.price > 0
        assert "UNIQLO" in data.title.upper() or "SHIRT" in data.title.upper()
        assert data.currency == "USD"
        assert layer == "L0_UNIQLO_RESOLVER"


@pytest.mark.asyncio
async def test_zara_resolver():
    url = "https://www.zara.com/us/en/heavy-weight-t-shirt-p00722300.html"
    mock_data = ScrapedData(
        title="Zara Heavy Weight T-Shirt",
        price=29.90,
        original_price=35.90,
        currency="USD",
        in_stock=True,
    )
    with patch.object(enterprise_api_resolvers, "resolve_zara", new=AsyncMock(return_value=mock_data)):
        data, layer = await enterprise_api_resolvers.try_resolve(url, "zara.com")
        assert data is not None
        assert data.price is not None and data.price > 0
        assert "ZARA" in data.title.upper()
        assert data.currency == "USD"
        assert layer == "L0_ZARA_RESOLVER"

