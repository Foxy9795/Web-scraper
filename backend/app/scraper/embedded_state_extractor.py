import json
import re
import logging
from typing import Optional, Dict, Any, List
from bs4 import BeautifulSoup
from app.scraper.base_parser import ScrapedData, parse_numeric_price
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.embedded_state_extractor")


class EmbeddedStateExtractor:
    """
    Extracts structured product data directly from serialized framework state trees
    (Next.js __NEXT_DATA__, React Server Components, Nuxt, Remix, Apollo Client, Redux, Shopify, BigCommerce, Magento).
    """

    @staticmethod
    def extract(html: str, url: str = "", domain: str = "") -> Optional[ScrapedData]:
        if not html:
            return None

        # 1. Next.js __NEXT_DATA__
        next_res = EmbeddedStateExtractor._extract_next_data(html, url, domain)
        if next_res and next_res.price and next_res.price > 0:
            return next_res

        # 2. Shopify Window Product Object
        shopify_res = EmbeddedStateExtractor._extract_shopify_window(html, url, domain)
        if shopify_res and shopify_res.price and shopify_res.price > 0:
            return shopify_res

        # 3. Redux / Nuxt / Remix / Window Initial State
        state_res = EmbeddedStateExtractor._extract_window_state(html, url, domain)
        if state_res and state_res.price and state_res.price > 0:
            return state_res

        # 4. React Server Component (RSC) chunks
        rsc_res = EmbeddedStateExtractor._extract_rsc_payload(html, url, domain)
        if rsc_res and rsc_res.price and rsc_res.price > 0:
            return rsc_res

        # 5. Magento / BigCommerce embedded JSON attributes
        platform_res = EmbeddedStateExtractor._extract_platform_dom_data(html, url, domain)
        if platform_res and platform_res.price and platform_res.price > 0:
            return platform_res

        return None

    @staticmethod
    def _extract_next_data(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">([^<]+)</script>', html)
        if not m:
            return None
        try:
            data = json.loads(m.group(1))
            props = data.get("props", {}).get("pageProps", {})
            return EmbeddedStateExtractor._search_tree_for_product(props, url, domain)
        except Exception as e:
            logger.debug(f"Failed to parse __NEXT_DATA__: {e}")
            return None

    @staticmethod
    def _extract_shopify_window(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        m = re.search(r'var\s+meta\s*=\s*(\{.*?"product":\s*\{.*?\}\s*\});', html, re.DOTALL)
        if not m:
            m = re.search(r'ShopifyAnalytics\.meta\.product\s*=\s*(\{.*?\});', html, re.DOTALL)
        if not m:
            return None
        try:
            raw = m.group(1)
            end_idx = raw.rfind("}")
            if end_idx != -1:
                raw = raw[: end_idx + 1]
            data = json.loads(raw)
            prod = data.get("product", data)
            if not isinstance(prod, dict):
                return None

            title = prod.get("title") or prod.get("name")
            variants = prod.get("variants", [])
            price = None
            orig_price = None
            in_stock = True
            sku = None

            if variants and isinstance(variants, list):
                v0 = variants[0]
                raw_p = v0.get("price")
                if raw_p is not None:
                    price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency="USD", domain=domain, source_type="shopify_variant")
                raw_orig = v0.get("compare_at_price")
                if raw_orig is not None:
                    orig_price = UniversalPriceSanitizer.parse_numeric_price(raw_orig, currency="USD", domain=domain, source_type="shopify_variant")
                in_stock = bool(v0.get("available", True))
                sku = v0.get("sku")

            img = None
            images = prod.get("images", [])
            if images and isinstance(images, list):
                img = images[0]

            if title and price:
                price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)
                return ScrapedData(
                    title=str(title).strip(),
                    price=price,
                    original_price=orig_price,
                    in_stock=in_stock,
                    image_url=upgrade_cdn_image_url(img) if img else None,
                    sku=sku,
                    store_domain=domain,
                    url=url,
                    resolution_layer="L3_EMBEDDED_STATE_SHOPIFY"
                )
        except Exception as e:
            logger.debug(f"Failed to parse shopify window state: {e}")
        return None

    @staticmethod
    def _extract_window_state(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        patterns = [
            r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\});\s*</script>',
            r'window\.__PRELOADED_STATE__\s*=\s*(\{.*?\});\s*</script>',
            r'window\.__APOLLO_STATE__\s*=\s*(\{.*?\});\s*</script>',
            r'window\.__remixContext\s*=\s*(\{.*?\});\s*</script>',
            r'window\.__NUXT__\s*=\s*(\{.*?\});\s*</script>',
            r'window\.__INITIAL_DATA__\s*=\s*(\{.*?\});\s*</script>',
            r'window\.BCData\s*=\s*(\{.*?\});',
            r'window\.jsContext\s*=\s*(\{.*?\});',
        ]
        for pat in patterns:
            m = re.search(pat, html, re.DOTALL)
            if m:
                try:
                    raw = m.group(1)
                    data = json.loads(raw)
                    res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain)
                    if res and res.price:
                        return res
                except Exception:
                    continue
        return None

    @staticmethod
    def _extract_platform_dom_data(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        # Magento data-mage-init JSON payload
        m_mage = re.search(r'data-mage-init=\'(\{.*?"priceBox":\s*\{.*?\}\s*\})\'', html, re.DOTALL)
        if m_mage:
            try:
                d = json.loads(m_mage.group(1))
                price_box = d.get("priceBox", {}).get("priceConfig", {}).get("prices", {})
                final_p = price_box.get("finalPrice", {}).get("amount")
                orig_p = price_box.get("oldPrice", {}).get("amount")
                if final_p:
                    return ScrapedData(
                        title=None,
                        price=float(final_p),
                        original_price=float(orig_p) if (orig_p and float(orig_p) > float(final_p)) else None,
                        store_domain=domain,
                        url=url,
                        resolution_layer="L3_MAGENTO_INIT"
                    )
            except Exception:
                pass
        return None

    @staticmethod
    def _extract_rsc_payload(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        chunks = re.findall(r'self\.__next_f\.push\(\[\d+,\s*"(.*?)"\]\)', html)
        if not chunks:
            return None
        full_stream = "".join(chunks)
        try:
            m_title = re.search(r'"(?:name|title|productTitle)":"([^"]+)"', full_stream)
            m_price = re.search(r'"(?:price|currentPrice|offerPrice|amount)":([0-9.]+)', full_stream)
            m_img = re.search(r'"(?:imageUrl|largeImage|thumbnail|image)":"([^"]+)"', full_stream)
            if m_title and m_price:
                title = m_title.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")
                price = float(m_price.group(1))
                img = m_img.group(1) if m_img else None
                return ScrapedData(
                    title=title.strip(),
                    price=price,
                    image_url=upgrade_cdn_image_url(img) if img else None,
                    store_domain=domain,
                    url=url,
                    resolution_layer="L3_REACT_SERVER_COMPONENT"
                )
        except Exception:
            pass
        return None

    @staticmethod
    def _search_tree_for_product(node: Any, url: str, domain: str, depth: int = 0) -> Optional[ScrapedData]:
        if depth > 10 or node is None:
            return None

        if isinstance(node, dict):
            title = node.get("title") or node.get("name") or node.get("productName") or node.get("heading")
            price_raw = (
                node.get("price")
                or node.get("currentPrice")
                or node.get("offerPrice")
                or node.get("salePrice")
                or node.get("priceAmount")
            )
            if not price_raw and "unitPrice" in node and not any(k in str(node.get("unitPrice")) for k in ["/oz", "/count", "/ct", "/lb"]):
                price_raw = node.get("unitPrice")

            price = UniversalPriceSanitizer.parse_numeric_price(price_raw, domain=domain, source_type="embedded_state")

            if title and price and price > 0 and len(str(title)) > 3:
                orig_raw = node.get("originalPrice") or node.get("wasPrice") or node.get("listPrice") or node.get("mrp") or node.get("regularPrice")
                orig_price = UniversalPriceSanitizer.parse_numeric_price(orig_raw, domain=domain, source_type="embedded_state")
                price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)

                img = node.get("image") or node.get("imageUrl") or node.get("heroImage") or node.get("primaryImage")
                if isinstance(img, list) and img:
                    img = img[0]
                if isinstance(img, dict):
                    img = img.get("url") or img.get("src")

                return ScrapedData(
                    title=str(title).strip(),
                    price=price,
                    original_price=orig_price,
                    image_url=upgrade_cdn_image_url(str(img)) if img else None,
                    store_domain=domain,
                    url=url,
                    resolution_layer="L3_EMBEDDED_STATE_TREE"
                )

            # Recurse children
            for k, v in node.items():
                if k in ("product", "pdp", "item", "productDetails", "productData", "initialData", "data", "catalog"):
                    res = EmbeddedStateExtractor._search_tree_for_product(v, url, domain, depth + 1)
                    if res:
                        return res

            for v in node.values():
                if isinstance(v, (dict, list)):
                    res = EmbeddedStateExtractor._search_tree_for_product(v, url, domain, depth + 1)
                    if res:
                        return res

        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    res = EmbeddedStateExtractor._search_tree_for_product(item, url, domain, depth + 1)
                    if res:
                        return res

        return None
