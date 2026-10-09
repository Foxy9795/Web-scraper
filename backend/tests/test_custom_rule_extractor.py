"""
test_custom_rule_extractor.py — Unit Tests for Visual & Custom CSS/XPath Rule Extractor.
"""

import pytest
from app.services.custom_rule_extractor import execute_custom_rules_on_html

SAMPLE_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>Mechanical Gaming Keyboard Pro</title>
    <meta property="og:image" content="https://example.com/images/keyboard.jpg" />
  </head>
  <body>
    <div class="product-container">
      <h1 id="custom-title">HyperX Alloy Origins Core Keyboard</h1>
      <div class="price-box">
        <span class="sale-price">$89.99</span>
        <span class="list-price">$119.99</span>
      </div>
      <div class="inventory">
        <span class="badge-stock">In Stock - Ships Tomorrow</span>
      </div>
    </div>
  </body>
</html>
"""

SAMPLE_OOS_HTML = """
<!DOCTYPE html>
<html>
  <body>
    <h2 class="title">Razer DeathAdder V3 Pro</h2>
    <div class="p-wrap">
      <div class="current">$149.99</div>
      <span class="availability-status">Sold Out Online</span>
    </div>
  </body>
</html>
"""


def test_custom_rule_extraction_css():
    rules = {
        "title_selector": "#custom-title",
        "price_selector": ".sale-price",
        "original_price_selector": ".list-price",
        "in_stock_selector": ".badge-stock",
        "image_selector": "meta[property='og:image']::attr(content)"
    }
    res = execute_custom_rules_on_html(SAMPLE_HTML, rules)
    assert res["ok"] is True
    data = res["data"]
    assert data["title"] == "HyperX Alloy Origins Core Keyboard"
    assert data["price"] == 89.99
    assert data["original_price"] == 119.99
    assert data["in_stock"] is True
    assert "keyboard.jpg" in data["image_url"]


def test_custom_rule_extraction_xpath():
    rules = {
        "title_selector": "//h1[@id='custom-title']/text()",
        "price_selector": "//span[@class='sale-price']/text()",
        "original_price_selector": "//span[@class='list-price']/text()"
    }
    res = execute_custom_rules_on_html(SAMPLE_HTML, rules)
    assert res["ok"] is True
    assert res["data"]["price"] == 89.99


def test_custom_rule_out_of_stock():
    rules = {
        "title_selector": ".title",
        "price_selector": ".current",
        "in_stock_selector": ".availability-status"
    }
    res = execute_custom_rules_on_html(SAMPLE_OOS_HTML, rules)
    assert res["ok"] is True
    assert res["data"]["in_stock"] is False
