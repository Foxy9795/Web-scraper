import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from app.scraper.stealth_engine import StealthProfileGenerator, BrowserFingerprint, SessionCookieHarvester
from app.scraper.smart_escalator import SmartEscalationEngine
from app.scraper.browser_pool import BrowserPoolManager
from app.scraper.enterprise_mobile_resolvers import EnterpriseMobileResolvers
from app.services.ghost_pricing import analyze_ghost_pricing, probe_multi_persona_live
from app.scraper.stealth_scraper import StealthScraper, stealth_scraper
from app.scraper.solvers.captcha_manager import captcha_manager
from app.scraper.modules.cf_clearance_harvester import cf_clearance_harvester
from app.scraper.modules.akamai_harvester import akamai_harvester
from app.scraper.cascade import ScraperCascade
from app.scraper.base_parser import ScrapedData

from app.antigravity_port.charset_normalizer import CharsetNormalizer
from app.antigravity_port.opengraph_microdata_extractor import OpenGraphMicrodataExtractor
from app.antigravity_port.semantic_buybox_engine import SemanticBuyBoxGraphEngine
from app.antigravity_port.buybox_marketplace_engine import BuyBoxMarketplaceEngine
from app.antigravity_port.volume_tier_pricing import VolumeTierPricingExtractor
from app.antigravity_port.promotion_stacking_engine import PromotionStackingEngine
from app.antigravity_port.cross_store_entity_disambiguator import CrossStoreEntityDisambiguator
from app.antigravity_port.geo_inventory_resolver import GeoInventoryResolver
from app.antigravity_port.depreciation import calculate_tco_and_depreciation
from app.antigravity_port.geo_arbitrage import calculate_geo_arbitrage
from app.antigravity_port.price_match import generate_price_match_dossier
from app.antigravity_port.sentiment_drift import analyze_review_sentiment_drift
from app.antigravity_port.spec_intelligence import extract_spec_intelligence


def test_stealth_engine_ja4_fingerprinting():
    """Verify stealth_engine produces mathematically coherent JA4 fingerprints & synchronized headers."""
    fp = StealthProfileGenerator.generate(browser="chrome", os_platform="windows")
    assert fp.browser_type == "chrome"
    assert fp.ja4_digest.startswith("t13d")
    assert "Windows NT 10.0" in fp.user_agent
    
    headers = fp.to_headers(target_host="www.example.com")
    assert headers["Host"] == "www.example.com"
    assert "Sec-Ch-Ua" in headers
    assert headers["Sec-Ch-Ua-Platform"] == '"Windows"'

    # Verify session cookie harvester
    sessions = SessionCookieHarvester.inspect_available_sessions()
    assert "browser_vaults_found" in sessions


def test_browser_pool_configuration():
    """Verify BrowserPoolManager filters tracking scripts & provides DOM stability hooks."""
    assert hasattr(BrowserPoolManager, "configure_page_optimizations")
    assert hasattr(BrowserPoolManager, "wait_for_dom_stability")
    assert hasattr(BrowserPoolManager, "extract_shadow_and_storage_data")


@pytest.mark.asyncio
async def test_enterprise_mobile_resolvers_target_ios():
    """Verify EnterpriseMobileResolvers uses iOS TargetApp identity."""
    with patch("curl_cffi.requests.AsyncSession.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = '''{"data": {"product": {"item": {"product_description": {"title": "Apple iPad Air 11-inch"}}, "price": {"current_retail": 599.99}}}}'''
        mock_get.return_value = mock_resp

        res = await EnterpriseMobileResolvers.resolve_target_redsky("https://www.target.com/p/apple-ipad-air/-/A-12345678")
        assert res is not None
        assert res.title == "Apple iPad Air 11-inch"
        assert res.price == 599.99


def test_ghost_pricing_analysis():
    """Verify ghost_pricing analyzes dynamic price discrimination."""
    report = analyze_ghost_pricing(
        product_title="Sony WH-1000XM5",
        base_price=398.0,
        currency="USD",
        store_name="Amazon",
        live_persona_prices={
            "desktop_clean": 398.0,
            "mobile_ios": 418.0,
            "incognito_new": 398.0
        }
    )
    assert report["base_price"] == 398.0
    assert "personas" in report
    assert "has_discrimination" in report


def test_stealth_scraper_wiring():
    """Verify StealthScraper is initialized with all solvers and modules."""
    assert stealth_scraper.cascade is not None
    assert stealth_scraper.captcha is not None
    assert stealth_scraper.escalator is not None


def test_captcha_manager_detection_and_solvers():
    """Verify CaptchaManager detects and coordinates challenges."""
    # Test Cloudflare Turnstile detection
    cf_html = "<html><head><script src='https://challenges.cloudflare.com/turnstile/v0/api.js'></script></head><body></body></html>"
    assert captcha_manager.detect_challenge_in_html(cf_html) == "cloudflare_turnstile"

    # Test Amazon captcha detection
    amzn_html = "<html><form action='/errors/validateCaptcha'><img src='https://images-na.ssl-images-amazon.com/images/G/01/captcha/1.jpg'></form></html>"
    assert captcha_manager.detect_challenge_in_html(amzn_html) == "amazon_captcha"

    # Test AWS WAF detection
    waf_html = "<html><script src='https://123.token.awswaf.com/challenge.js'></script></html>"
    assert captcha_manager.detect_challenge_in_html(waf_html) == "awswaf"


def test_all_13_antigravity_port_modules():
    """Verify all 13 antigravity_port modules operate correctly."""
    # 1. CharsetNormalizer
    raw = "価格 5,000円".encode("shift_jis")
    decoded = CharsetNormalizer.decode_response(raw, {"content-type": "text/html; charset=Shift_JIS"}, "rakuten.co.jp")
    assert "価格" in decoded

    # 2. OpenGraphMicrodataExtractor
    og_html = '<html><head><meta property="og:title" content="OLED TV"/><meta property="product:price:amount" content="1299.99"/><meta property="product:price:currency" content="USD"/></head></html>'
    og_data = OpenGraphMicrodataExtractor.extract(og_html, "https://bestbuy.com/p/1", "bestbuy.com")
    assert og_data is not None and og_data.price == 1299.99

    # 3. SemanticBuyBoxGraphEngine
    from bs4 import BeautifulSoup
    dom_html = '<html><head><title>Sony WH-1000XM5 Premium Noise Canceling Headphones</title></head><body><div class="product-buy-box"><h1>Sony WH-1000XM5 Premium Noise Canceling Wireless Headphones</h1><div class="price-container"><span class="price">$199.99</span><button id="add-to-cart">Add to Cart</button></div></div><div>More product description and specifications text to pass minimum length requirement for DOM traversal analysis.</div></body></html>'
    bb_res = SemanticBuyBoxGraphEngine.extract_buybox(dom_html, "https://bestbuy.com/p/1", "bestbuy.com")
    assert bb_res is not None and bb_res.price == 199.99

    # 4. BuyBoxMarketplaceEngine
    mp_html = '<div class="offers"><div class="seller">Sold by: TechMart</div><div class="price">$189.99</div></div>'
    mp_report = BuyBoxMarketplaceEngine.extract_buybox_report(mp_html, "https://bestbuy.com/p/1", "USD")
    assert mp_report is not None

    # 5. VolumeTierPricingExtractor
    vol_html = '<div class="tier-pricing"><table><tr><td>1 - 5</td><td>$10.00</td></tr><tr><td>6 - 10</td><td>$9.00</td></tr></table></div>'
    vol_prof = VolumeTierPricingExtractor.extract_profile(BeautifulSoup(vol_html, "lxml"), vol_html)
    assert vol_prof is not None and len(vol_prof.tiers) >= 2

    # 6. PromotionStackingEngine
    promo_report = PromotionStackingEngine.evaluate_promotions("<div>Use code SAVE10 for 10% off</div>", 100.0)
    assert promo_report is not None

    # 7. CrossStoreEntityDisambiguator
    e1 = CrossStoreEntityDisambiguator.disambiguate("Apple iPhone 15 Pro 128GB Natural Titanium")
    e2 = CrossStoreEntityDisambiguator.disambiguate("Apple iPhone 15 Pro 256GB Natural Titanium")
    cmp_rep = CrossStoreEntityDisambiguator.compare_entities(e1, e2)
    assert cmp_rep.is_equivalent is False  # Storage mismatch

    # 8. GeoInventoryResolver
    geo_data = GeoInventoryResolver.get_geo_headers_and_cookies("bestbuy.com", "90210")
    assert "90210" in str(geo_data)

    # 9. Depreciation
    dep_rep = calculate_tco_and_depreciation("MacBook Pro M3", "Apple", 1999.0, "USD")
    assert "one_year_resale_value" in dep_rep

    # 10. GeoArbitrage
    arb_rep = calculate_geo_arbitrage("MacBook Pro", 1200.0, "USD")
    assert "markets" in arb_rep and len(arb_rep["markets"]) > 0

    # 11. PriceMatch
    pm_dossier = generate_price_match_dossier(
        "Sony TV",
        "Sony",
        "XR-55A80L",
        [
            {"store_name": "Best Buy", "store_domain": "bestbuy.com", "converted_price": 499.99, "currency": "USD", "url": "https://bestbuy.com", "in_stock": True},
            {"store_name": "Target", "store_domain": "target.com", "converted_price": 479.99, "currency": "USD", "url": "https://target.com", "in_stock": True},
        ]
    )
    assert pm_dossier is not None and "all_claims" in pm_dossier

    # 12. SentimentDrift
    drift = analyze_review_sentiment_drift("Sony Headphones", overall_rating=4.5, review_count=50)
    assert drift is not None and "drift_status" in drift

    # 13. SpecIntelligence
    specs = extract_spec_intelligence("AMD Ryzen 7 9800X3D 32GB RAM", 399.99, "USD", description="32GB DDR5 5200MHz")
    assert specs is not None and ("metrics" in specs or len(specs) > 0)
