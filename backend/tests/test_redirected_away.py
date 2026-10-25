"""A rendered page whose canonical address is ANOTHER site's page is not a reading of the requested product (barkbox.com -> bark.co campaign page)."""
from app.scraper.cascade import ScraperCascade
from app.scraper.cascade_helpers import canonical_points_elsewhere

PRICED_LD = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"%s",'
             '"offers":{"@type":"Offer","price":"29.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script>')


def _page(canonical: str, name: str = "Super Chewer subscription") -> str:
    return f'<html><head><title>{name}</title><link rel="canonical" href="{canonical}">{PRICED_LD % name}</head><body><h1>{name}</h1>' + "x" * 3000 + "</body></html>"


def test_a_product_sent_to_another_sites_campaign_page_is_not_that_product():
    html = _page("https://bark.co/pages/join-superchewer-fext-ff")
    url = "https://www.barkbox.com/products/1-month-bright"
    assert canonical_points_elsewhere(html, url) is True
    data, tag = ScraperCascade().extract_from_rendered_html(html, url)
    assert data is None and tag == "REDIRECTED_AWAY"


def test_the_same_product_slug_on_a_sister_site_is_kept():
    html = _page("https://www.harmanaudio.com/1046.html", "JBL Flip 6")
    assert canonical_points_elsewhere(html, "https://www.jbl.com/1046.html") is False


def test_a_canonical_on_the_same_site_or_with_no_canonical_is_never_a_redirect():
    assert canonical_points_elsewhere(_page("https://shop.example.com/p/other-name"), "https://www.example.com/p/widget") is False
    assert canonical_points_elsewhere("<html><head></head><body>" + "x" * 3000 + "</body></html>", "https://www.example.com/p/widget") is False
    assert canonical_points_elsewhere("", "https://www.example.com/p/widget") is False
