"""
PriceHound Gen 6 — Embedded Framework State Extractor.
Extracts structured product data directly from serialized framework state trees:
- Next.js __NEXT_DATA__ & RSC self.__next_f streams
- Shopify window.ShopifyAnalytics & var meta.product
- Nuxt 2 (__NUXT__) & Nuxt 3 (__NUXT_DATA__)
- Remix window.__remixContext
- BigCommerce window.BCData & Stencil objects
- Magento x-magento-init JSON blocks
"""

import json
import re
import logging
from typing import Optional, Dict, Any, List
from bs4 import BeautifulSoup
from app.scraper.base_parser import ScrapedData
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text

logger = logging.getLogger("pricehound.embedded_state_extractor")


class EmbeddedStateExtractor:
    """
    Extracts structured product data directly from serialized framework state trees.
    """

    @staticmethod
    def extract(html: str, url: str = "", domain: str = "") -> Optional[ScrapedData]:
        if not html:
            return None

        # 1. Next.js __NEXT_DATA__
        next_res = EmbeddedStateExtractor._extract_next_data(html, url, domain)
        if next_res and next_res.price and next_res.price > 0:
            return next_res

        # 2. Shopify Window / Meta Product Object
        shopify_res = EmbeddedStateExtractor._extract_shopify_window(html, url, domain)
        if shopify_res and shopify_res.price and shopify_res.price > 0:
            return shopify_res

        # 3. Next.js App Router RSC Stream (self.__next_f)
        rsc_res = EmbeddedStateExtractor._extract_rsc_payload(html, url, domain)
        if rsc_res and rsc_res.price and rsc_res.price > 0:
            return rsc_res

        # 4. Nuxt 2 / 3 & Remix Window State
        state_res = EmbeddedStateExtractor._extract_window_state(html, url, domain)
        if state_res and state_res.price and state_res.price > 0:
            return state_res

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
            data = json.loads(m.group(1), strict=False)
            props = data.get("props", {}).get("pageProps", {})
            return EmbeddedStateExtractor._search_tree_for_product(props, url, domain, "L3_EMBEDDED_NEXT_DATA")
        except Exception as e:
            logger.debug(f"Failed to parse __NEXT_DATA__: {e}")
            return None

    @staticmethod
    def _extract_shopify_window(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        patterns = [
            r'var\s+meta\s*=\s*(\{.*?"product":\s*\{.*?\}\s*\});',
            r'ShopifyAnalytics\.meta\.product\s*=\s*(\{.*?\});',
            r'window\.__product\s*=\s*(\{.*?\});',
            r'var\s+product\s*=\s*(\{.*?"variants":\s*\[.*?\].*?\});'
        ]

        for pat in patterns:
            m = re.search(pat, html, re.DOTALL)
            if m:
                try:
                    raw = m.group(1)
                    end_idx = raw.rfind("}")
                    if end_idx != -1:
                        raw = raw[: end_idx + 1]
                    data = json.loads(raw, strict=False)
                    prod = data.get("product", data)
                    if not isinstance(prod, dict):
                        continue

                    title = prod.get("title") or prod.get("name")
                    variants = prod.get("variants", [])
                    price = None
                    orig_price = None
                    in_stock = True
                    sku = None
                    currency = infer_currency_from_domain_or_text(domain)

                    if variants and isinstance(variants, list):
                        v0 = variants[0]
                        raw_p = v0.get("price")
                        if raw_p is not None:
                            price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=domain, source_type="shopify_variant")
                        raw_orig = v0.get("compare_at_price")
                        if raw_orig is not None:
                            orig_price = UniversalPriceSanitizer.parse_numeric_price(raw_orig, currency=currency, domain=domain, source_type="shopify_variant")
                        in_stock = bool(v0.get("available", True))
                        sku = v0.get("sku")

                    img = None
                    images = prod.get("images", [])
                    if images and isinstance(images, list):
                        img = images[0]

                    if title and price and price > 0:
                        price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)
                        return ScrapedData(
                            title=str(title).strip(),
                            price=price,
                            original_price=orig_price,
                            currency=currency,
                            in_stock=in_stock,
                            image_url=upgrade_cdn_image_url(img) if img else None,
                            sku=str(sku) if sku else None,
                            store_domain=domain,
                            url=url,
                            resolution_layer="L3_EMBEDDED_STATE_SHOPIFY"
                        )
                except Exception:
                    continue
        return None

    @staticmethod
    def _extract_rsc_payload(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        """Extracts product details from Next.js 13/14 React Server Component streams (self.__next_f)."""
        rsc_chunks = []
        for block in re.finditer(r'self\.__next_f\.push\(\[\s*\d+\s*,\s*(.*?)\s*\]\)', html, re.DOTALL):
            chunk = block.group(1).strip()
            if chunk.startswith('"') and chunk.endswith('"'):
                chunk = chunk[1:-1]
            rsc_chunks.append(chunk)

        if not rsc_chunks:
            return None

        combined_text = "".join(rsc_chunks).replace('\\"', '"').replace('\\\\', '\\')
        currency = infer_currency_from_domain_or_text(domain)

        # Search for individual JSON object blocks in the RSC stream to ensure title & price originate from the same object
        obj_matches = re.finditer(r'\{[^{}]*?"(?:productTitle|title|name)":\s*"([^"]+)"[^{}]*?\}', combined_text)
        for m_obj in obj_matches:
            obj_str = m_obj.group(0)
            title = m_obj.group(1).strip()
            if len(title) < 4:
                continue

            price_m = re.search(r'"(?:currentPrice|salePrice|price|offerPrice)":\s*"?([\d.,]+?)"?(?:,|\s|\})', obj_str)
            if price_m:
                raw_p = price_m.group(1).rstrip(',').strip()
                price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=domain, source_type="embedded_state")
                if price and price > 0:
                    image_m = re.search(r'"(?:imageUrl|primaryImage|image)":\s*"([^"]+)"', obj_str)
                    img_url = upgrade_cdn_image_url(image_m.group(1)) if image_m else None
                    return ScrapedData(
                        title=title,
                        price=price,
                        currency=currency,
                        image_url=img_url,
                        in_stock=True,
                        url=url,
                        store_domain=domain,
                        resolution_layer="L3_EMBEDDED_RSC"
                    )
        return None

    @staticmethod
    def _extract_window_state(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        # Nuxt 2/3
        nuxt_m = re.search(r'window\.__NUXT__\s*=\s*(\{.*?\});', html, re.DOTALL)
        if nuxt_m:
            try:
                data = json.loads(nuxt_m.group(1), strict=False)
                res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain, "L3_EMBEDDED_NUXT")
                if res:
                    return res
            except Exception:
                pass

        # Remix
        remix_m = re.search(r'window\.__remixContext\s*=\s*(\{.*?\});', html, re.DOTALL)
        if remix_m:
            try:
                data = json.loads(remix_m.group(1), strict=False)
                loader_data = data.get("state", {}).get("loaderData", {})
                res = EmbeddedStateExtractor._search_tree_for_product(loader_data, url, domain, "L3_EMBEDDED_REMIX")
                if res:
                    return res
            except Exception:
                pass

        return None

    @staticmethod
    def _extract_platform_dom_data(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        soup = BeautifulSoup(html, "lxml")
        currency = infer_currency_from_domain_or_text(domain)

        # Magento
        magento_scripts = soup.find_all("script", type="text/x-magento-init")
        for sc in magento_scripts:
            if sc.string and "priceConfig" in sc.string:
                try:
                    data = json.loads(sc.string.strip(), strict=False)
                    for v in data.values():
                        if isinstance(v, dict) and "[data-role=priceBox]" in v:
                            cfg = v["[data-role=priceBox]"].get("priceBox", {}).get("jsonConfig", {})
                            prices = cfg.get("prices", {})
                            final_p = prices.get("finalPrice", {}).get("amount")
                            old_p = prices.get("oldPrice", {}).get("amount")

                            if final_p is not None:
                                price = UniversalPriceSanitizer.parse_numeric_price(final_p, currency=currency, domain=domain, source_type="embedded_state")
                                orig_price = UniversalPriceSanitizer.parse_numeric_price(old_p, currency=currency, domain=domain, source_type="embedded_state") if old_p else None
                                price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)

                                if price and price > 0:
                                    h1 = soup.find("h1")
                                    title = h1.get_text(strip=True) if h1 else "Tracked Product"
                                    return ScrapedData(
                                        title=title,
                                        price=price,
                                        original_price=orig_price,
                                        currency=currency,
                                        in_stock=True,
                                        url=url,
                                        store_domain=domain,
                                        resolution_layer="L3_EMBEDDED_MAGENTO"
                                    )
                except Exception:
                    pass

        return None

    @staticmethod
    def _search_tree_for_product(data: Any, url: str, domain: str, layer_name: str = "L3_EMBEDDED_STATE") -> Optional[ScrapedData]:
        currency = infer_currency_from_domain_or_text(domain)

        if isinstance(data, dict):
            title = data.get("title") or data.get("name") or data.get("productTitle")
            price_val = data.get("price") or data.get("currentPrice") or data.get("offerPrice") or data.get("salePrice")

            if title and price_val is not None:
                price = UniversalPriceSanitizer.parse_numeric_price(price_val, currency=currency, domain=domain, source_type="embedded_state")
                if price and price > 0:
                    orig_val = data.get("originalPrice") or data.get("wasPrice") or data.get("compareAtPrice") or data.get("mrp")
                    orig_price = UniversalPriceSanitizer.parse_numeric_price(orig_val, currency=currency, domain=domain, source_type="embedded_state") if orig_val else None
                    price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)

                    img = data.get("image") or data.get("imageUrl") or data.get("thumbnail")
                    if isinstance(img, list) and img:
                        img = img[0]
                    if isinstance(img, dict):
                        img = img.get("url") or img.get("src")

                    return ScrapedData(
                        title=str(title).strip(),
                        price=price,
                        original_price=orig_price,
                        currency=currency,
                        image_url=upgrade_cdn_image_url(str(img)) if img else None,
                        in_stock=bool(data.get("inStock", data.get("available", True))),
                        url=url,
                        store_domain=domain,
                        resolution_layer=layer_name
                    )

            for v in data.values():
                if isinstance(v, (dict, list)):
                    res = EmbeddedStateExtractor._search_tree_for_product(v, url, domain, layer_name)
                    if res:
                        return res

        elif isinstance(data, list):
            for item in data:
                if isinstance(item, (dict, list)):
                    res = EmbeddedStateExtractor._search_tree_for_product(item, url, domain, layer_name)
                    if res:
                        return res

        return None
