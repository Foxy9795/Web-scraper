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
