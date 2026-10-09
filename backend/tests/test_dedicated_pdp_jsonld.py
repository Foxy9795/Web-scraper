"""The JSON-LD branch of scrape_dedicated_store_pdp used to crash (swallowed by a broad except) for every store, so discovery silently found only Amazon."""
import asyncio
import json

from app.scraper.all_850_stores import scrape_dedicated_store_pdp


def _page(image):
    ld = {
        "@context": "https://schema.org", "@type": "Product", "name": "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition",
        "image": image,
        "offers": {"@type": "Offer", "price": "549.99", "priceCurrency": "USD", "availability": "https://schema.org/InStock"},
    }
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body><h1>x</h1></body></html>'


def _run(image, title="ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition"):
    return asyncio.run(scrape_dedicated_store_pdp(_page(image), "https://www.example-shop.com/p/asus-dual-5060ti", title, "ASUS"))


def test_jsonld_product_with_string_image_is_read():
    data = _run("https://cdn.example-shop.com/p/5060ti.jpg")
    assert data is not None and data.price == 549.99 and data.currency == "USD"


def test_jsonld_product_with_imageobject_is_read():
    data = _run({"@type": "ImageObject", "url": "https://cdn.example-shop.com/p/5060ti.jpg"})
    assert data is not None and data.price == 549.99
    assert (data.image_url or "").endswith("5060ti.jpg")


def test_jsonld_product_of_another_model_is_rejected():
    assert _run("https://cdn.example-shop.com/a.jpg", title="ASUS Dual GeForce RTX 5070 12GB GDDR7 OC Edition") is None
