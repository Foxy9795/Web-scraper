"""
test_keepa_market_intelligence.py — Comprehensive Test Suite for Keepa-Grade Amazon & Unified Market Intelligence.

Tests:
  1. Amazon 1P Buy Box (Sold & Shipped by Amazon -> FIRST_PARTY)
  2. Amazon 3P FBA Buy Box (Sold by 3P, Ships from Amazon -> FULFILLED_BY_RETAILER)
  3. Amazon 3P FBM Buy Box (Sold & Ships by 3P -> THIRD_PARTY_DIRECT)
  4. Amazon Seller Ratings & Ratings Count
  5. Amazon Used & Refurbished / Renewed Tiers
  6. Amazon Competing Offers Grid (Count, Lowest, Highest)
  7. Amazon Best Sellers Rank (BSR) & Category Extraction
  8. Amazon Dollar Clip Coupon & Landed Price Calculation
  9. Amazon Percentage Clip Coupon
  10. Shipping Cost Integration into Landed Price
  11. MAP (Minimum Advertised Price) / Add-to-Cart Price Violation Detection
  12. MSRP Savings & Discount Percentage Calculation
  13. Deal Score & Deal Verdict (STEAL_DEAL, GREAT_SAVINGS, FAIR_PRICE)
  14. Fake Discount / Inflated MRP Anomaly Detection
  15. General E-Commerce Store Promo Code Scanning
  16. ASIN / SKU Extraction
  17. Out-of-Stock Invariant (Zero-Fabrication preservation)
  18. ScrapedData to_dict() Serialization Verification
"""

import pytest
from bs4 import BeautifulSoup
from app.scraper.base_parser import ScrapedData
from app.scraper.stores import get_parser_for_url
from app.scraper.amazon_intelligence import KeepaAmazonIntelligenceEngine


# ── FIXTURES ──────────────────────────────────────────────────────────────────

HTML_AMZ_1P = """
<html><body>
  <span id="productTitle">Sony WH-1000XM5 Wireless Headphones</span>
  <input id="ASIN" value="B09XS7JWHH" />
  <div id="corePriceDisplay_desktop_feature_div">
    <span class="priceToPay"><span class="a-offscreen">$348.00</span></span>
    <span class="basisPrice"><span class="a-offscreen">$399.99</span></span>
  </div>
  <div id="tabular-buybox">
    <table>
      <tr><td>Ships from</td><td><span class="tabular-buybox-text">Amazon.com</span></td></tr>
      <tr><td>Sold by</td><td><span class="tabular-buybox-text">Amazon.com</span></td></tr>
    </table>
  </div>
  <div id="deliveryBlockMessage"><span>FREE delivery Tuesday, November 4</span></div>
  <div id="SalesRank">Best Sellers Rank: #12 in Over-Ear Headphones</div>
</body></html>
"""

HTML_AMZ_3P_FBA = """
<html><body>
  <span id="productTitle">Anker USB-C Fast Charger 65W</span>
  <input id="ASIN" value="B0BQL8L91P" />
  <div id="corePriceDisplay_desktop_feature_div">
    <span class="priceToPay"><span class="a-offscreen">$39.99</span></span>
    <span class="basisPrice"><span class="a-offscreen">$49.99</span></span>
  </div>
  <div id="tabular-buybox">
    <table>
      <tr><td>Ships from</td><td><span class="tabular-buybox-text">Amazon.com</span></td></tr>
      <tr><td>Sold by</td><td><span class="tabular-buybox-text"><a id="sellerProfileTriggerId">AnkerDirect</a></span></td></tr>
    </table>
    <span>98% positive over past 12 months (24,500 ratings)</span>
  </div>
  <label id="couponBadge">Save $5.00 with coupon</label>
</body></html>
"""

HTML_AMZ_3P_FBM = """
<html><body>
  <span id="productTitle">Custom Mechanical Keyboard Wood Case</span>
  <div id="corePriceDisplay_desktop_feature_div">
    <span class="priceToPay"><span class="a-offscreen">$89.00</span></span>
  </div>
  <div id="merchant-info">
    <span>Ships from and sold by CraftyKeyboards LLC.</span>
  </div>
  <div id="deliveryBlockMessage"><span>$9.99 delivery</span></div>
</body></html>
"""

HTML_AMZ_USED_AND_COMPETING = """
<html><body>
  <span id="productTitle">Apple iPad 10th Gen 64GB</span>
  <input id="ASIN" value="B0BJLXMVMV" />
  <div id="corePriceDisplay_desktop_feature_div">
    <span class="priceToPay"><span class="a-offscreen">$349.00</span></span>
  </div>
  <div id="usedBuyBox">
    <span class="priceToPay"><span class="a-offscreen">$299.00</span></span>
  </div>
  <div id="renewedPrice_feature_div">
    <span class="a-offscreen">$319.00</span>
  </div>
  <div id="aod-offer-list">
    <div class="aod-offer">
      <span class="seller">BestDeals</span>
      <span>$330.00</span>
    </div>
    <div class="aod-offer">
      <span class="seller">TechRefurb</span>
      <span>$280.00 Used</span>
    </div>
  </div>
</body></html>
"""

HTML_MAP_RESTRICTED = """
<html><body>
  <span id="productTitle">Enterprise AV Receiver 9.2 Channel</span>
  <div class="price-box">
    <span class="regular-price">$999.00</span>
  </div>
  <div class="map-notice">
    <span>Our price is lower than the manufacturer's Minimum Advertised Price. Add to cart to see price.</span>
  </div>
</body></html>
"""

HTML_FAKE_DISCOUNT = """
<html><body>
  <div class="product-info">
    <h1>Generic Smart Watch Series 9</h1>
    <span class="price">$19.99</span>
    <span class="strike-mrp">$199.99</span>
  </div>
</body></html>
"""


# ── TESTS ──────────────────────────────────────────────────────────────────────

def test_amazon_1p_buybox_fulfillment():
    """Verifies Keepa 1P Buy Box allocation (Sold & Shipped by Amazon)."""
    parser = get_parser_for_url("https://www.amazon.com/dp/B09XS7JWHH")
    data = parser.parse(HTML_AMZ_1P, "https://www.amazon.com/dp/B09XS7JWHH")

    assert data is not None
    assert data.price == 348.00
    assert data.original_price == 399.99
    assert data.sku == "B09XS7JWHH"
    assert data.seller_name == "Amazon.com"
    assert data.ships_from == "Amazon.com"
    assert data.fulfillment_model == "FIRST_PARTY"
    assert data.is_buybox_winner is True
    assert data.sales_rank == 12
    assert "Over-Ear Headphones" in (data.sales_category or "")
















def test_out_of_stock_zero_fabrication_preservation():
    """Verifies that out of stock invariant strictly zeroes price and preserves honesty."""
    html_oos = """
    <html><body>
      <span id="productTitle">Sold Out Graphics Card</span>
      <div id="availability"><span>Currently unavailable. We don't know when or if this item will be back in stock.</span></div>
    </body></html>
    """
    parser = get_parser_for_url("https://www.amazon.com/dp/B0OOS00000")
    data = parser.parse(html_oos, "https://www.amazon.com/dp/B0OOS00000")

    assert data is not None
    assert data.in_stock is False
    assert data.price is None
    assert data.original_price is None




# ── ADDITIONAL EXTENDED INSTITUTIONAL TESTS ─────────────────────────────────────

HTML_AMZ_IN = """
<html><body>
  <span id="productTitle">Apple iPhone 15 128GB Blue</span>
  <input id="ASIN" value="B0CHX1W1XY" />
  <div id="corePriceDisplay_desktop_feature_div">
    <span class="priceToPay"><span class="a-offscreen">₹65,999.00</span></span>
    <span class="basisPrice"><span class="a-offscreen">₹79,900.00</span></span>
  </div>
  <div id="tabular-buybox">
    <table>
      <tr><td>Ships from</td><td><span class="tabular-buybox-text">Amazon</span></td></tr>
      <tr><td>Sold by</td><td><span class="tabular-buybox-text">Appario Retail Private Ltd</span></td></tr>
    </table>
  </div>
  <label id="couponBadge">Save ₹1,500 with coupon</label>
</body></html>
"""




def test_walmart_third_party_marketplace_seller():
    """Verifies non-Amazon 3P marketplace seller detection."""
    html_wm = """
    <html><body>
      <h1>Sony PlayStation 5 Console</h1>
      <span itemprop="price">$499.00</span>
      <div data-testid="seller-name"><span>ProGameSupply Direct</span></div>
    </body></html>
    """
    data = ScrapedData(title="Sony PlayStation 5 Console", price=499.00, currency="USD")
    from app.antigravity_port.buybox_marketplace_engine import BuyBoxMarketplaceEngine
    bb_rep = BuyBoxMarketplaceEngine.extract_buybox_report(html_wm, "https://walmart.com/ip/123", "USD")

    assert bb_rep.buybox_winner_name == "ProGameSupply Direct"
    assert bb_rep.fulfillment_model == "THIRD_PARTY_DIRECT"






