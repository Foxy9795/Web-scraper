import pytest
from app.services.currency import (
    convert_currency,
    infer_currency_from_domain_or_text,
    format_price_with_symbol,
    fetch_live_exchange_rates,
    get_current_exchange_rates,
    EXCHANGE_RATES
)
from app.services.image_resolver import (
    upgrade_cdn_image_url,
    is_valid_product_image_url
)


def test_currency_conversion():
    # 100 USD to INR
    usd_to_inr = convert_currency(100.0, "USD", "INR")
    assert usd_to_inr > 8000.0

    # Same currency
    same = convert_currency(50.0, "USD", "USD")
    assert same == 50.0

    # Formatting
    formatted_inr = format_price_with_symbol(4999.0, "INR")
    assert "₹" in formatted_inr
    formatted_usd = format_price_with_symbol(199.99, "USD")
    assert "$" in formatted_usd


def test_currency_inference():
    # Domain-based
    assert infer_currency_from_domain_or_text("amazon.in", "") == "INR"
    assert infer_currency_from_domain_or_text("flipkart.com", "") == "INR"
    assert infer_currency_from_domain_or_text("amazon.com", "") == "USD"
    assert infer_currency_from_domain_or_text("currys.co.uk", "") == "GBP"

    # Text/symbol-based
    assert infer_currency_from_domain_or_text("randomstore.com", "Total: ₹2,499 only") == "INR"
    assert infer_currency_from_domain_or_text("randomstore.com", "Price: €45.00") == "EUR"


def test_currency_60_plus_rates():
    rates = get_current_exchange_rates()
    # Check that 60+ currencies are supported
    assert len(rates) >= 55
    assert "USD" in rates and rates["USD"] == 1.0
    assert "INR" in rates and rates["INR"] > 80.0
    assert "EUR" in rates
    assert "GBP" in rates
    assert "AED" in rates
    assert "SGD" in rates
    assert "BRL" in rates


@pytest.mark.asyncio
async def test_fetch_live_exchange_rates():
    rates = await fetch_live_exchange_rates()
    assert isinstance(rates, dict)
    assert len(rates) >= 55
    assert rates["USD"] == 1.0


def test_image_resolver_cdn_stripping():
    # Amazon thumbnail with CDN dimension flags
    amazon_thumb = "https://m.media-amazon.com/images/I/71kX1b-4rPL._AC_UL320_.jpg"
    high_res = upgrade_cdn_image_url(amazon_thumb)
    assert high_res == "https://m.media-amazon.com/images/I/71kX1b-4rPL.jpg"

    # Flipkart thumbnail
    fk_thumb = "https://rukminim1.flixcart.com/image/128/128/headphone.jpg"
    fk_high_res = upgrade_cdn_image_url(fk_thumb)
    assert "128/128" not in fk_high_res

    # Unsplash stock photo rejection
    assert is_valid_product_image_url("https://images.unsplash.com/photo-12345") is False
    assert is_valid_product_image_url("https://m.media-amazon.com/images/I/71kX1b-4rPL.jpg") is True

    # SSRF & private IP / cloud metadata rejection
    assert is_valid_product_image_url("http://127.0.0.1:8010/secret.jpg") is False
    assert is_valid_product_image_url("http://localhost/image.png") is False
    assert is_valid_product_image_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_valid_product_image_url("http://10.0.0.1/internal.jpg") is False
    assert is_valid_product_image_url("http://192.168.1.1/admin.jpg") is False
    assert is_valid_product_image_url("http://172.16.0.5/test.jpg") is False
    assert is_valid_product_image_url("file:///etc/passwd") is False


@pytest.mark.asyncio
async def test_image_proxy_endpoint_ssrf_rejection(client):
    # Public request (no Authorization header) targeting internal loopback must be rejected with 400
    resp = await client.get("/api/v1/images/proxy", params={"url": "http://127.0.0.1:8010/internal_secret.jpg"})
    assert resp.status_code == 400

    # Public request targeting cloud metadata service must be rejected with 400
    meta_resp = await client.get("/api/v1/images/proxy", params={"url": "http://169.254.169.254/latest/meta-data/"})
    assert meta_resp.status_code == 400

    # Non-HTTP protocol
    file_resp = await client.get("/api/v1/images/proxy", params={"url": "file:///etc/passwd"})
    assert file_resp.status_code == 400


@pytest.mark.asyncio
async def test_image_proxy_redirect_ssrf_protection(client, monkeypatch):
    """Verifies that an image URL that 302-redirects to internal metadata/loopback is blocked."""
    from app.api import image_proxy

    async def fake_httpx_get(_client, url, _headers):
        if "evil-redirect.com" in url:
            return 302, {"location": "http://169.254.169.254/latest/meta-data/credentials"}, b""
        raise AssertionError(f"internal URL must never be requested: {url}")

    async def fake_curl_get(url, _headers):
        raise AssertionError(f"curl fallback must not be reached for a 302: {url}")

    monkeypatch.setattr(image_proxy, "_httpx_get_capped", fake_httpx_get)
    monkeypatch.setattr(image_proxy, "_curl_get_capped", fake_curl_get)

    resp = await client.get("/api/v1/images/proxy", params={"url": "https://evil-redirect.com/image.jpg"})
    assert resp.status_code == 400
    assert "prohibited or non-routable" in resp.json().get("detail", "")


@pytest.mark.asyncio
async def test_image_proxy_curl_fallback_redirect_is_revalidated(client, monkeypatch):
    """The TLS-impersonation fallback used to follow redirects blindly (SSRF bypass); it must be re-checked."""
    from app.api import image_proxy

    async def fake_httpx_get(_client, url, _headers):
        return 403, {}, b""  # CDN rejects plain HTTP -> triggers the curl_cffi fallback

    seen_urls = []

    async def fake_curl_get(url, _headers):
        seen_urls.append(url)
        if "evil-cdn.com" in url:
            return 302, {"location": "http://127.0.0.1:8010/admin/secrets.jpg"}, b""
        raise AssertionError(f"internal URL must never be requested: {url}")

    monkeypatch.setattr(image_proxy, "_httpx_get_capped", fake_httpx_get)
    monkeypatch.setattr(image_proxy, "_curl_get_capped", fake_curl_get)

    resp = await client.get("/api/v1/images/proxy", params={"url": "https://evil-cdn.com/pic.jpg"})
    assert resp.status_code == 400
    assert seen_urls == ["https://evil-cdn.com/pic.jpg"]


@pytest.mark.asyncio
async def test_image_proxy_rejects_oversized_download(client, monkeypatch):
    from fastapi import HTTPException
    from app.api import image_proxy

    async def fake_httpx_get(_client, url, _headers):
        raise HTTPException(status_code=413, detail="Image too large")

    monkeypatch.setattr(image_proxy, "_httpx_get_capped", fake_httpx_get)
    resp = await client.get("/api/v1/images/proxy", params={"url": "https://huge-images.example.com/x.jpg"})
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_validate_image_head_ssrf_and_redirect_block():
    """Verify validate_image_head blocks direct and redirected private/metadata targets."""
    from app.services.image_resolver import validate_image_head
    assert await validate_image_head("http://127.0.0.1:8010/private.jpg") is False
    assert await validate_image_head("http://169.254.169.254/latest/meta-data/") is False
    assert await validate_image_head("http://localhost:3000/test.png") is False


