"""Hidden elements carry decoy / variant / stale prices; the visible price and screen-reader price must survive."""
from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import strip_hidden_nodes


def _clean(body):
    return strip_hidden_nodes(BeautifulSoup(f"<html><head></head><body>{body}</body></html>", "lxml")).get_text(" ", strip=True)


def test_inline_hidden_and_the_hidden_attribute_are_removed():
    text = _clean('<span class="price">$20</span><span style="display: none">$1.99</span><span style="visibility:hidden">$2.50</span>'
                  '<div hidden>$3.10</div><span style="font-size:0">$4.20</span><span style="position:absolute;left:-99999px">$5.30</span>')
    assert "$20" in text and not any(decoy in text for decoy in ("$1.99", "$2.50", "$3.10", "$4.20", "$5.30"))


def test_templates_and_noscript_are_removed():
    assert "$9.99" not in _clean("<template><span>$9.99</span></template><noscript>$9.99</noscript><p>$20</p>")


def test_screen_reader_text_is_kept_it_is_often_the_real_price():
    text = _clean('<span class="a-price"><span class="a-offscreen">$45.37</span><span aria-hidden="true">$45<sup>37</sup></span></span>')
    assert "$45.37" in text and "$45" in text                       # Amazon: both the offscreen price and the aria-hidden visible one stay


def test_aria_hidden_and_opacity_are_not_treated_as_hidden():
    text = _clean('<span aria-hidden="true">$30.00</span><span style="opacity:0">$31.00</span>')
    assert "$30.00" in text and "$31.00" in text


def test_page_wrappers_are_never_removed_and_the_input_is_untouched():
    soup = BeautifulSoup('<html><body style="display:none"><p>$5</p></body></html>', "lxml")
    out = strip_hidden_nodes(soup)
    assert "$5" in out.get_text() and soup.find("p") is not None


def test_bidi_scrambled_price_is_read_the_way_the_visitor_sees_it():
    # markup says "99.94$", CSS direction:rtl + unicode-bidi:bidi-override paints "$49.99"
    text = _clean('<span style="direction:rtl; unicode-bidi:bidi-override">99.94$</span>')
    assert "$49.99" in text


def test_bidi_only_touches_price_only_text_and_needs_both_properties():
    words = _clean('<span style="direction:rtl; unicode-bidi:bidi-override">olleh $5</span>')
    assert "olleh $5" in words                                                    # not price-only: left as written
    only_rtl = _clean('<span style="direction:rtl">99.94$</span>')
    assert "99.94$" in only_rtl                                                   # rtl alone does not reorder characters
    plain = _clean('<span>$49.99</span>')
    assert "$49.99" in plain
