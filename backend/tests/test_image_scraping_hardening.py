"""Hardening tests for image extraction, srcset parsing, proxy fallbacks, and new-arrivals image normalization."""
import pytest
from bs4 import BeautifulSoup

from app.api.image_proxy import _fetch_image, _read_disk_cache
from app.services.image_resolver import (
    _srcset_urls,
    extract_product_image_candidates,
    normalize_product_image_url,
)
from app.services.new_arrivals import parse_store_list


def test_srcset_preserves_cloudinary_comma_transforms():
    srcset = (
        "https://res.cloudinary.com/demo/image/upload/w_400,c_limit,q_auto/shoe.jpg 400w, "
        "https://res.cloudinary.com/demo/image/upload/w_1200,c_limit,q_auto/shoe.jpg 1200w"
    )
    urls = _srcset_urls(srcset)
    assert urls == [
        "https://res.cloudinary.com/demo/image/upload/w_1200,c_limit,q_auto/shoe.jpg",
        "https://res.cloudinary.com/demo/image/upload/w_400,c_limit,q_auto/shoe.jpg",
    ]


def test_normalize_unescapes_json_slashes_and_strips_fragments():
    url = normalize_product_image_url(
        r"https:\/\/cdn.example.com\/images\/shoe.jpg#zoom",
        "https://example.com/product/1",
    )
    assert url == "https://cdn.example.com/images/shoe.jpg"


def test_extract_candidates_reads_picture_sources_and_skips_related_containers():
    html = """
    <html>
      <header><img src="https://cdn.example.com/brand-header.png" /></header>
      <main>
        <div class="product-gallery">
          <picture>
            <source srcset="https://cdn.example.com/hero-400.jpg 400w, https://cdn.example.com/hero-1600.jpg 1600w" />
            <img src="https://cdn.example.com/hero-400.jpg" />
          </picture>
        </div>
        <section class="related-products">
          <img src="https://cdn.example.com/other-product-1.jpg" />
        </section>
      </main>
    </html>
    """
    soup = BeautifulSoup(html, "html.parser")
    candidates = extract_product_image_candidates(soup, "https://example.com/p/1")
    assert "https://cdn.example.com/hero-1600.jpg" in candidates
    assert "https://cdn.example.com/other-product-1.jpg" not in candidates
    assert "https://cdn.example.com/brand-header.png" not in candidates


def test_read_disk_cache_survives_corrupt_non_utf8_header(tmp_path):
    corrupt = tmp_path / "bad.cache"
    corrupt.write_bytes(b"\xff\xfe\xfa\x00\nhello")
    assert _read_disk_cache(str(corrupt)) is None


@pytest.mark.asyncio
async def test_fetch_image_falls_back_to_original_url_on_404(monkeypatch):
    calls = []

    async def fake_httpx_get(client, target, headers):
        calls.append(target)
        if target.endswith("1600"):
            return 404, {}, b""
        return 200, {"content-type": "image/jpeg"}, b"\xff\xd8\xff\xe0" + b"0" * 64

    async def fake_safe(url):
        return True

    monkeypatch.setattr("app.api.image_proxy._httpx_get_capped", fake_httpx_get)
    monkeypatch.setattr("app.api.image_proxy.is_safe_url_host_async", fake_safe)

    body, ctype = await _fetch_image(
        "https://cdn.shopify.com/s/files/1/shoe.jpg?width=1600",
        fallback_url="https://cdn.shopify.com/s/files/1/shoe.jpg?width=600",
    )
    assert ctype == "image/jpeg"
    assert len(body) >= 32
    assert calls == [
        "https://cdn.shopify.com/s/files/1/shoe.jpg?width=1600",
        "https://cdn.shopify.com/s/files/1/shoe.jpg?width=600",
    ]


def test_new_arrivals_normalizes_and_filters_images():
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "products": [
            {
                "title": "Valid Product",
                "handle": "valid-product",
                "published_at": now,
                "images": [{"src": "//cdn.shopify.com/s/files/1/shoe_300x300.jpg"}],
            },
            {
                "title": "Stock Photo Product",
                "handle": "stock-photo",
                "published_at": now,
                "images": [{"src": "https://images.unsplash.com/photo-12345"}],
            },
        ]
    }
    items = parse_store_list("example.myshopify.com", payload)
    assert len(items) == 2
    assert items[0]["image_url"] == "https://cdn.shopify.com/s/files/1/shoe.jpg"
    assert items[1]["image_url"] is None
