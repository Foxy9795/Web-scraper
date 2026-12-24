import pytest
from app.scraper.stores import get_parser_for_url, PARSER_REGISTRY
from app.scraper.stores.selector_table import SELECTOR_TABLE

def test_selector_table_domains_registered():
    """Verify all newly added domains in SELECTOR_TABLE are properly instantiated in PARSER_REGISTRY."""
    for domain in SELECTOR_TABLE:
        parser = get_parser_for_url(f"https://www.{domain}/product/test-item")
        assert parser is not None, f"Parser for {domain} was not found in registry"

def test_selector_table_price_extraction():
    """Test extracting prices for sample markup-only stores added to SELECTOR_TABLE."""
    # Test Coolblue
    coolblue_parser = get_parser_for_url("https://www.coolblue.nl/product/123/item")
    html_coolblue = '''
    <html>
      <body>
        <h1>Coolblue Headphones</h1>
        <div class="sales-price__current">€ 249,00</div>
        <div class="sales-price__former">€ 299,00</div>
      </body>
    </html>
    '''
    data = coolblue_parser.parse(html_coolblue, "https://www.coolblue.nl/product/123/item")
    assert data is not None
    assert data.price == 249.0
    assert data.original_price == 299.0
    assert data.currency == "EUR"
    assert data.title == "Coolblue Headphones"

    # Test Darty
    darty_parser = get_parser_for_url("https://www.darty.com/nav/achat/item.html")
    html_darty = '''
    <html>
      <body>
        <h1>Smartphone Darty</h1>
        <div class="price-final">899,99 €</div>
      </body>
    </html>
    '''
    data_darty = darty_parser.parse(html_darty, "https://www.darty.com/nav/achat/item.html")
    assert data_darty is not None
    assert data_darty.price == 899.99
    assert data_darty.currency == "EUR"
    assert data_darty.title == "Smartphone Darty"

    # Test Digitec Galaxus
    digitec_parser = get_parser_for_url("https://www.digitec.ch/en/s1/product/123")
    html_digitec = '''
    <html>
      <body>
        <h1>Digitec Monitor</h1>
        <div data-testid="product-price"><span>450.00</span></div>
      </body>
    </html>
    '''
    data_digitec = digitec_parser.parse(html_digitec, "https://www.digitec.ch/en/s1/product/123")
    assert data_digitec is not None
    assert data_digitec.price == 450.0
    assert data_digitec.currency == "CHF"
    assert data_digitec.title == "Digitec Monitor"
