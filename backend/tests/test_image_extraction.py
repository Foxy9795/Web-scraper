from bs4 import BeautifulSoup

from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.services.image_resolver import extract_product_image_candidates


def test_html_image_extraction_resolves_lazy_sources_and_prefers_largest_srcset():
    html = """
    <html><head><meta property="og:image" content="/media/hero-small.jpg"></head>
    <body><div class="product-gallery"><img
      src="/media/placeholder.jpg"
      data-src="/media/hero.jpg"
      srcset="/media/hero-480.jpg 480w, /media/hero-1200.jpg 1200w"></div></body></html>
    """
    candidates = extract_product_image_candidates(
        BeautifulSoup(html, "lxml"), "https://shop.example/products/headphones"
    )

    assert candidates[0] == "https://shop.example/media/hero-small.jpg"
    assert "https://shop.example/media/hero.jpg" in candidates
    assert candidates.index("https://shop.example/media/hero-1200.jpg") < candidates.index(
        "https://shop.example/media/hero-480.jpg"
    )


def test_jsonld_relative_image_url_is_resolved_against_product_url():
    html = """
    <script type="application/ld+json">
    {"@type":"Product","name":"Headphones","image":[{"@type":"ImageObject","url":"/images/headphones.jpg"}],
    "offers":{"price":"129.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}
    </script>
    """
    result = extract_schema_jsonld(html, "https://shop.example/products/headphones")

    assert result is not None
    assert result.image_url == "https://shop.example/images/headphones.jpg"
    assert result.image_candidates == [result.image_url]
