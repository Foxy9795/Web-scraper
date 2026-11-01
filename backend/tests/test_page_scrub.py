"""Personal data never reaches the saved copy of a store page (second Opus review, 2026-11-01), and the scrub never changes what a price reader sees."""
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.services.page_scrub import scrub_personal

PAGE = """<html><head><title>Phone</title><meta name="csrf-token" content="abcDEF123secret">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Phone X","offers":{"@type":"Offer","price":"499.00","priceCurrency":"USD"}}</script></head>
<body><span id="nav-link-accountList-nav-line-1">Hello, Siddharth Kumar</span>
<span id="glow-ingress-line2">Mumbai 400001</span>
<form><input type="hidden" name="authenticity_token" value="tok-9f8e7d"><input type="hidden" value="sess-123" name="session-id"></form>
<p>Questions? support@shop.example.com or mail me at someone.private@gmail.com</p><h1>Phone X</h1><span class="price">$499.00</span></body></html>"""


def test_name_location_tokens_and_emails_are_removed():
    out = scrub_personal(PAGE)
    for secret in ("Siddharth Kumar", "400001", "abcDEF123secret", "tok-9f8e7d", "sess-123", "someone.private@gmail.com", "support@shop.example.com"):
        assert secret not in out, secret


def test_the_price_a_reader_sees_is_the_same_after_the_scrub():
    before = extract_schema_jsonld(PAGE, "https://shop.example.com/p/phone-x")
    after = extract_schema_jsonld(scrub_personal(PAGE), "https://shop.example.com/p/phone-x")
    assert before.price == after.price == 499.0 and "$499.00" in scrub_personal(PAGE)


def test_empty_input_is_returned_as_is():
    assert scrub_personal("") == "" and scrub_personal(None) is None
