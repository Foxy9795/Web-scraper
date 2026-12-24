from app.scraper.cascade import ScraperCascade
from app.scraper.stock_signals import oura_retail_partner_market


PANEL = '''<div data-cy="or4-charger-product-options-panel"><h1>Oura Ring 4 Charger</h1>
  <span data-cy="product-detail-price">$59</span>
  <button data-cy="add-to-cart-button" disabled>Add to Cart</button>
  <p data-cy="blocked-add-to-cart-message">Available in India at <a href="https://www.croma.com/">Cromā</a>
  and <a href="https://www.amazon.in/">Amazon</a></p></div>'''


def test_regional_retail_only_notice_preserves_catalog_price():
    schema = '''<script type="application/ld+json">{"@type":"Product","name":"Oura Ring 4 Charger",
      "offers":{"@type":"Offer","price":59,"priceCurrency":"USD","availability":"https://schema.org/InStock"}}
      </script>'''
    data, _ = ScraperCascade().extract_from_rendered_html(schema + PANEL, "https://ouraring.com/store/accessories/oura-ring-4-charger")
    assert (data.price, data.currency) == (59, "USD")
    assert (data.stock_status, data.availability_detail, data.location_used) == ("unknown", "retail_partners_only", "India")
    assert data.ships_to_location is None


def test_active_buy_box_and_hidden_template_do_not_signal_retail_only():
    assert oura_retail_partner_market(PANEL.replace(" disabled", "")) is None
    assert oura_retail_partner_market(PANEL.replace("<p ", "<p hidden ")) is None
