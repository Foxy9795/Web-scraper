import json
import logging
import re
from typing import Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from app.scraper.base_parser import ScrapedData, parse_numeric_price, extract_domain

logger = logging.getLogger("pricehound.universal_engines")


class UniversalPlatformDetector:
    """Detects standard e-commerce platforms (Shopify, WooCommerce, Magento, BigCommerce)."""

    @staticmethod
    def detect_platform(html: str, url: str) -> Optional[str]:
        html_lower = html.lower()
        if "cdn.shopify.com" in html_lower or "shopify.com/s/files" in html_lower or "window.shopify" in html_lower:
            return "shopify"
        if "woocommerce" in html_lower or "wc-block" in html_lower or "wp-content/plugins/woocommerce" in html_lower:
            return "woocommerce"
        if "mage/cookies" in html_lower or "var require = {" in html_lower or "magento" in html_lower:
            return "magento"
        if "cdn.bigcommerce.com" in html_lower or "stencil-utils" in html_lower:
            return "bigcommerce"
        return None


def parse_shopify_product_json(data: dict, url: str) -> Optional[ScrapedData]:
    """Parses Shopify product object from /products/<handle>.js or /products.json."""
    if not isinstance(data, dict):
        return None

    product = data.get("product") if "product" in data else data
    if not isinstance(product, dict):
        return None

    title = product.get("title")
    if not title:
        return None

    variants = product.get("variants", [])
    if not variants or not isinstance(variants, list):
        return None

    first_variant = variants[0]
    raw_price = first_variant.get("price")
    # Shopify prices can be in cents or floating strings
    price = parse_numeric_price(raw_price)
    if price and price > 1000 and "." not in str(raw_price) and isinstance(raw_price, int):
        price = price / 100.0  # e.g. 2999 -> 29.99

    compare_at = first_variant.get("compare_at_price")
    original_price = parse_numeric_price(compare_at)
    if original_price and original_price > 1000 and "." not in str(compare_at) and isinstance(compare_at, int):
        original_price = original_price / 100.0

    in_stock = bool(first_variant.get("available", True))

    # Images
    image_url = None
    images = product.get("images", [])
    if images and isinstance(images, list):
        first_img = images[0]
        if isinstance(first_img, str):
            image_url = first_img
        elif isinstance(first_img, dict):
            image_url = first_img.get("src") or first_img.get("url")

    domain = extract_domain(url)

    return ScrapedData(
        title=title,
        price=price if price else 0.0,
        original_price=original_price,
        currency="USD",
        in_stock=in_stock,
        image_url=image_url,
        url=url,
        store_domain=domain,
        resolution_layer="layer1_httpx_shopify"
    )


def parse_woocommerce_html(html: str, url: str) -> Optional[ScrapedData]:
    """Parses WooCommerce markup if JSON-LD or API did not respond."""
    soup = BeautifulSoup(html, "html.parser")
    title_el = soup.find("h1", class_=re.compile(r"product_title|entry-title"))
    if not title_el:
        return None

    title = title_el.get_text(strip=True)
    price_el = soup.find("p", class_="price") or soup.find("span", class_="woocommerce-Price-amount")
    if not price_el:
        return None

    # Handle ins / del for sales
    ins_el = price_el.find("ins")
    del_el = price_el.find("del")
    if ins_el:
        price = parse_numeric_price(ins_el.get_text())
        original_price = parse_numeric_price(del_el.get_text()) if del_el else None
    else:
        price = parse_numeric_price(price_el.get_text())
        original_price = None

    if not price or price <= 0:
        return None

    # Image
    img_el = soup.find("div", class_="woocommerce-product-gallery__image")
    image_url = None
    if img_el and img_el.find("img"):
        image_url = img_el.find("img").get("src")

    domain = extract_domain(url)
    return ScrapedData(
        title=title,
        price=price,
        original_price=original_price,
        currency="USD",
        in_stock=True,
        image_url=image_url,
        url=url,
        store_domain=domain,
        resolution_layer="layer1_httpx_woocommerce"
    )
