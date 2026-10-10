"""Recorded bot-wall pages must be recognised as walls (so they are reported as BLOCKED and never parsed for a price)."""
from pathlib import Path

from app.scraper.cascade import is_challenge_page

FIX = Path(__file__).parent / "fixtures" / "html" / "challenges"


def test_akamai_behavioural_challenge_is_a_wall():
    html = (FIX / "akamai_behavioral_macys.html").read_text(encoding="utf-8")
    assert is_challenge_page(html)


def test_a_normal_product_page_is_not_a_wall():
    html = (Path(__file__).parent / "fixtures" / "html" / "bestbuy.html").read_text(encoding="utf-8", errors="replace")
    assert not is_challenge_page(html)


# -- interstitial walls recorded from real stores (per-visit tokens redacted) ---------------------------------------------------------------------
import pytest  # noqa: E402

from app.scraper.antibot_detector import interstitial_wall  # noqa: E402
from app.scraper.cascade import LAST_SEEN_PAGE, ScraperCascade  # noqa: E402
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier  # noqa: E402

@pytest.fixture(autouse=True)
def _forget_the_seen_page():
    """extract_from_rendered_html remembers the page it read in a ContextVar of the test process; a later test of the coverage harness must not inherit it."""
    yield
    LAST_SEEN_PAGE.set("")


RECORDED_WALLS = [
    # (fixture, url it answered, provider, why the document is a wall)
    ("client_challenge_hollisterco.html", "https://www.hollisterco.com/shop/us/new-641669241", "client_challenge", "<title>Client Challenge</title> + /_fs-ch-<id>/ script loader"),
    ("aws_waf_challenge_zepto.html", "https://www.zeptonow.com/cn/paan-corner/cigarettes/cid/x/scid/y", "aws_waf", "AwsWafIntegration.getToken() then reload"),
    ("akamai_interstitial_zara.html", "https://www.zara.com/ae/en/midi-check-fringed-skirt-p08038144.html", "akamai", "/_sec/verify?provider=interstitial + bm-verify refresh"),
    ("alibaba_punish_lazada_sg.html", "https://www.lazada.sg/products/autolswtest-product-do-not-buy-202401261603-0-i2994236016.html", "alibaba_punish", "_____tmd_____/punish?x5secdata redirect, action captcha"),
    ("bot_page_flag_mytheresa.html", "https://www.mytheresa.com/int/en/women/fendi-baguette-aviator-sunglasses-black-p01182136", "bot_page_flag", "window.isBotPage = true"),
    ("baleen_cdiscount.html", "https://www.cdiscount.com/maison/cuisson/tefal-ingenio-emotion-batterie-de-cuisine-13-piece/f-1178901-tefl897ds04.html", "baleen", "__blnChallengeStore"),
    ("queue_failover_patagonia.html", "https://www.patagonia.com/product/lightweight-beach-towel/20031.html", "queue_failover", "'Hang Tight! Routing to checkout' waiting page"),
    ("shape_script_only_shell_nordstrom.html", "https://www.nordstrom.com/s/kids-antora-triclimate-jacket-big-kid/7696410", "shape", "a document whose body is one obfuscated script (istlWasHere) and no text"),
]


@pytest.mark.parametrize("fixture,url,provider,why", RECORDED_WALLS, ids=[w[0] for w in RECORDED_WALLS])
def test_recorded_interstitial_walls_are_walls_everywhere_it_matters(fixture, url, provider, why):
    html = (FIX / fixture).read_text(encoding="utf-8")
    assert interstitial_wall(html)["provider"] == provider, why
    assert is_challenge_page(html), "fetch_html / every layer must refuse to parse it"
    # the failure reason (BLOCKED outcome, 12 h cadence, hand-off to the extension) comes from the classifier
    result = ResponseClassifier.classify(200, html, url=url)
    assert result.category == ResponseCategory.CAPTCHA_CHALLENGE and result.challenge_type
    assert ScraperCascade().extract_from_rendered_html(html, url)[0] is None, "a wall never yields a product"


def test_imperva_pardon_our_interruption_is_a_wall_for_fetch_html_too():
    html = (FIX / "imperva_pardon_our_interruption_boots.html").read_text(encoding="utf-8")
    assert is_challenge_page(html)
    assert ResponseClassifier.classify(200, html).category == ResponseCategory.SOFT_BLOCK


def test_a_vendor_script_inside_a_rich_page_is_not_an_interstitial():
    """Product pages embed the same vendor scripts passively; only a tiny document (or an empty body) is the challenge."""
    product = (Path(__file__).parent / "fixtures" / "html" / "bestbuy.html").read_text(encoding="utf-8", errors="replace")
    product = product.replace("</body>", "<p>Noise canceling headphones with a 30 hour battery and multipoint pairing.</p>" * 600 + "</body>", 1)   # a real product page is far bigger than any challenge document
    assert len(product) > 40_000
    for marker in ("AwsWafIntegration.getToken()", "window.isBotPage = true", "/_sec/verify?provider=interstitial", "window['istlWasHere'] = true;"):
        page = product.replace("</body>", f"<script>{marker}</script></body>", 1)
        assert interstitial_wall(page) is None, marker
        assert not is_challenge_page(page), marker


def test_the_shape_script_with_a_real_page_around_it_is_not_a_wall():
    page = "<html><head><title>Jacket</title></head><body><script>window['istlWasHere'] = true;</script><h1>Kids Antora Triclimate Jacket</h1><p>Waterproof shell with a fleece liner.</p></body></html>"
    assert interstitial_wall(page) is None
