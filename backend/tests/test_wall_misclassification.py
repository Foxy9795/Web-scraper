"""
Labelled pairs on RECORDED pages (tests/fixtures/html/walls/*.gz, saved by the coverage runs): a large product page that merely mentions reCAPTCHA field names
or an auth0 data attribute is NOT a wall (BarkBox, recorded as CAPTCHA_TRIGGERED / MISSING_DOM_SELECTOR), and real challenge / block / maintenance pages still are.
"""
import gzip
import sys
from pathlib import Path

import pytest

from app.scraper.cascade_helpers import is_challenge_page, rendered_product_despite_status
from app.scraper.page_type import has_priced_product_jsonld
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier, is_rich_priced_product_page
from app.scraper.wall_pages import wall_page_reason

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import measure_store_coverage as msc  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "html" / "walls"
WALL_CATEGORIES = {ResponseCategory.CAPTCHA_CHALLENGE, ResponseCategory.LOGIN_WALL, ResponseCategory.SOFT_BLOCK}


def page(name: str) -> str:
    return gzip.decompress((FIX / f"{name}.html.gz").read_bytes()).decode("utf-8", errors="replace")


# ── the false positive ──────────────────────────────────────────────────────────────────────────────────────────────────────────

BARK = "barkbox_pdp_with_ambient_recaptcha_auth0"


def test_the_barkbox_page_carries_priced_product_jsonld_and_ambient_wall_tokens():
    html = page(BARK)
    assert len(html) > 600_000 and has_priced_product_jsonld(html) and is_rich_priced_product_page(html)
    assert "g-recaptcha-response" in html and "data-auth0-domain" in html     # the tokens that fooled the classifier


@pytest.mark.parametrize("status", [200, 403])
def test_a_rich_priced_product_page_is_never_classed_a_wall(status):
    result = ResponseClassifier.classify(status, page(BARK), {}, url="https://www.barkbox.com/products/1-month-bright")
    assert result.category not in WALL_CATEGORIES, (status, result.category, result.reason)
    assert result.category == ResponseCategory.VALID_PRODUCT_PAGE


def test_a_503_with_a_rich_product_page_is_a_server_error_not_a_captcha():
    assert ResponseClassifier.classify(503, page(BARK), {}, url="").category == ResponseCategory.TEMPORARY_SERVER_ERROR


def test_the_browser_tier_keeps_a_rendered_product_page_whose_navigation_status_was_an_error():
    html = page(BARK)
    assert rendered_product_despite_status(html, 403) and rendered_product_despite_status(html, 503)
    assert not rendered_product_despite_status(html, 404)               # a genuine error status is still an error page
    assert not is_challenge_page(html)
    assert wall_page_reason(html) is None


def test_the_harness_does_not_relabel_the_barkbox_page_as_a_wall():
    assert msc.wall_failure_for_page("MISSING_DOM_SELECTOR", page(BARK)) == ("MISSING_DOM_SELECTOR", None)


# ── real walls stay walls ───────────────────────────────────────────────────────────────────────────────────────────────────────

CLASSIFIER_WALLS = ["wall_torrid_datadome", "wall_hoka_captcha", "wall_netaporter_captcha", "wall_adorama_captcha"]


@pytest.mark.parametrize("name", CLASSIFIER_WALLS)
def test_recorded_challenge_pages_are_still_classed_as_walls(name):
    html = page(name)
    assert not is_rich_priced_product_page(html)
    assert ResponseClassifier.classify(200, html, {}, url="").category in WALL_CATEGORIES
    assert ResponseClassifier.classify(403, html, {}, url="").category in WALL_CATEGORIES
    assert not rendered_product_despite_status(html, 403)
    assert wall_page_reason(html)


def test_a_challenge_page_that_also_prints_a_price_is_still_a_wall():
    html = "<html><head><title>Just a moment...</title></head><body>" + "x" * 30000 + "<div id='challenge-stage'></div><p>$29.99</p></body></html>"
    assert ResponseClassifier.classify(200, html, {}, url="").category == ResponseCategory.CAPTCHA_CHALLENGE
    assert not is_rich_priced_product_page(html)


def test_priced_jsonld_in_a_page_that_announces_itself_as_a_challenge_does_not_save_it():
    ld = '<script type="application/ld+json">{"@type":"Product","name":"x","offers":{"@type":"Offer","price":"9.99"}}</script>'
    html = "<html><head><title>Just a moment...</title>" + ld + "</head><body>" + "y" * 30000 + "g-recaptcha</body></html>"
    assert not is_rich_priced_product_page(html)
    assert ResponseClassifier.classify(503, html, {}, url="").category == ResponseCategory.CAPTCHA_CHALLENGE


# ── harness labels: the stores filed NO_PRICE that were walls ───────────────────────────────────────────────────────────────────

LABELLED_WALLS = {
    "wall_newegg_are_you_a_human": "human check",
    "wall_coolblue_human_verification": "human check",
    "wall_fnac_maintenance": "maintenance",
    "wall_pichau_maintenance": "maintenance",
    "wall_galaxus_akamai_shell": "Akamai",
    "wall_digitec_akamai_shell": "Akamai",
    "wall_bstn_request_not_allowed": "block notice",
    "wall_nordstrom_unusual_activity": "block notice",
    "wall_torrid_datadome": "classifier",
}


@pytest.mark.parametrize("name,kind", sorted(LABELLED_WALLS.items()))
def test_wall_and_maintenance_pages_are_labelled_blocked_not_no_price(name, kind):
    reason = wall_page_reason(page(name))
    assert reason and kind.lower() in reason.lower(), reason
    failure, why = msc.wall_failure_for_page("MISSING_DOM_SELECTOR", page(name))
    assert failure in msc.WALL_FAILURES and why == reason


def test_a_failure_the_cascade_already_called_a_wall_is_kept_and_a_real_category_page_is_not_relabelled():
    assert msc.wall_failure_for_page("CAPTCHA_TRIGGERED", "<html></html>") == ("CAPTCHA_TRIGGERED", None)
    assert msc.wall_failure_for_page("MISSING_DOM_SELECTOR", page("notwall_mediaexpert_category")) == ("MISSING_DOM_SELECTOR", None)
    assert msc.wall_failure_for_page("MISSING_DOM_SELECTOR", "") == ("MISSING_DOM_SELECTOR", None)
    assert msc.wall_failure_for_page("MISSING_DOM_SELECTOR", "<html><head><title>Maintenance</title></head><body></body></html>")[0] in msc.WALL_FAILURES


def test_a_human_check_title_is_found_on_a_large_page_but_not_on_a_priced_product_page():
    assert is_challenge_page(page("wall_newegg_are_you_a_human"))          # 100 KB: the old 60 KB size limit hid it
    ld = '<script type="application/ld+json">{"@type":"Product","name":"x","offers":{"@type":"Offer","price":"9.99"}}</script>'
    odd_product = "<html><head><title>Are you a human? tee</title>" + ld + "</head><body>" + "z" * 90000 + "</body></html>"
    assert not is_challenge_page(odd_product)


@pytest.mark.asyncio
async def test_scrape_one_records_the_wall_it_read(tmp_path, monkeypatch):
    from app.scraper.cascade import LAST_SEEN_PAGE, note_seen_page
    import asyncio

    class Fake:
        async def scrape(self, url):
            await asyncio.sleep(0)
            LAST_SEEN_PAGE.set("")   # a context variable can carry a page over from an earlier test
            note_seen_page(page("wall_newegg_are_you_a_human"), rendered=True)
            return None, "FAILED"

    monkeypatch.setattr(msc, "HTML_DIR", None)
    result = await msc.scrape_one(Fake(), {"url": "https://www.newegg.com/p/N82E16803894001"})
    assert result["failure"] in msc.WALL_FAILURES and "human check" in result["wall_page"]
    assert "not_product_page" not in result
