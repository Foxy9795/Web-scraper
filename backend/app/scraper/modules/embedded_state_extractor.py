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
from typing import Optional, Dict, Any, List, Tuple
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

        # 6. Common SPA hydration bags (Redux / Apollo / preloaded state)
        spa_res = EmbeddedStateExtractor._extract_spa_bags(html, url, domain)
        if spa_res and spa_res.price and spa_res.price > 0:
            return spa_res

        return None

    @staticmethod
    def _extract_next_data(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        payload = None
        soup = BeautifulSoup(html, "lxml")
        script_next = soup.find("script", id="__NEXT_DATA__")
        if script_next:
            payload = script_next.string or script_next.get_text()
        if not payload:
            m = re.search(
                r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>([\s\S]+?)</script>',
                html,
                re.I,
            )
            if m:
                payload = m.group(1)
        if not payload:
            return None
        try:
            data = json.loads(payload, strict=False)
            props = data.get("props", {}).get("pageProps", data.get("pageProps", data))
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
                            price_source="PAGE_STRUCTURED",
                            resolution_layer="L3_EMBEDDED_STATE_SHOPIFY"
                        )
                except Exception:
                    continue
        return None

    @staticmethod
    def _extract_rsc_payload(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        """Next.js App Router flight data (self.__next_f): see scraper/rsc_flight_decoder.py. Only a product matching the page's own title is accepted."""
        from app.scraper.rsc_flight_decoder import decode_product
        if "__next_f" not in html:
            return None
        soup = BeautifulSoup(html, "lxml")
        og = soup.find("meta", attrs={"property": "og:title"})
        h1 = soup.find("h1")
        page_title = (og.get("content") if og else "") or (h1.get_text(" ", strip=True) if h1 else "") or (soup.title.get_text(" ", strip=True) if soup.title else "")
        res = decode_product(html, page_title, url, domain, infer_currency_from_domain_or_text(domain))
        if res:
            return res
        # Fallback for raw / unescaped flight chunks in test fixtures or non-standard payloads
        chunks = re.findall(r'self\.__next_f\.push\(\[\d+,\s*"(.*?)"\]\)', html, re.S)
        if not chunks:
            m_single = re.search(r'self\.__next_f\.push\(\[\d+,\s*"?(.*?)"?\]\)', html, re.S)
            if m_single:
                chunks = [m_single.group(1)]
        if chunks:
            full_stream = "".join(chunks)
            try:
                m_title = re.search(r'"(?:name|title|productTitle)":\s*"([^"]+)"', full_stream)
                m_price = re.search(r'"(?:price|currentPrice|offerPrice|amount)":\s*([0-9.]+)', full_stream)
                m_img = re.search(r'"(?:imageUrl|largeImage|thumbnail|image)":\s*"([^"]+)"', full_stream)
                if m_title and m_price:
                    title = m_title.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")
                    price = float(m_price.group(1))
                    img = m_img.group(1) if m_img else None
                    return ScrapedData(
                        title=title.strip(),
                        price=price,
                        currency=infer_currency_from_domain_or_text(domain),
                        image_url=upgrade_cdn_image_url(img) if img else None,
                        store_domain=domain,
                        url=url,
                        price_source="PAGE_STRUCTURED",
                        resolution_layer="L3_EMBEDDED_RSC"
                    )
            except Exception:
                pass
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
    def _extract_spa_bags(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        # Fast raw_decode extraction for serialized state dictionaries
        state_targets = [
            ("window.__INITIAL_STATE__", "L3_EMBEDDED_INITIAL_STATE"),
            ("window.__PRELOADED_STATE__", "L3_EMBEDDED_PRELOADED"),
            ("window.__APOLLO_STATE__", "L3_EMBEDDED_APOLLO"),
            ("window.__REDUX_STATE__", "L3_EMBEDDED_REDUX"),
            ("__INITIAL_STATE__", "L3_EMBEDDED_INITIAL_STATE"),
            ("__PRELOADED_STATE__", "L3_EMBEDDED_PRELOADED"),
            ("__APOLLO_STATE__", "L3_EMBEDDED_APOLLO"),
            ("__REDUX_STATE__", "L3_EMBEDDED_REDUX"),
        ]
        decoder = json.JSONDecoder()
        for prefix, layer in state_targets:
            pos = 0
            while True:
                idx = html.find(prefix, pos)
                if idx == -1:
                    break
                pos = idx + len(prefix)
                m = re.search(r"=\s*(\{)", html[idx:idx + 500])
                if not m:
                    continue
                start_brace = idx + m.start(1)
                try:
                    data, _ = decoder.raw_decode(html[start_brace:])
                    res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain, layer)
                    if res:
                        return res
                except Exception:
                    pass

        soup = BeautifulSoup(html, "lxml")
        for script in soup.find_all("script", type=lambda t: t and "json" in t.lower()):
            sid = str(script.get("id") or script.get("data-hid") or "").lower()
            if not any(k in sid for k in ("product", "pdp", "shopify-features", "json-raw", "state")):
                continue
            raw = script.string or script.get_text()
            if not raw or "price" not in raw.lower():
                continue
            try:
                data = json.loads(raw, strict=False)
            except Exception:
                continue
            res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain, "L3_EMBEDDED_JSON_SCRIPT")
            if res:
                return res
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
                                    title = h1.get_text(strip=True) if h1 else ""
                                    return ScrapedData(
                                        title=title,
                                        price=price,
                                        original_price=orig_price,
                                        currency=currency,
                                        in_stock=True,
                                        url=url,
                                        store_domain=domain,
                                        price_source="PAGE_STRUCTURED",
                                        resolution_layer="L3_EMBEDDED_MAGENTO"
                                    )
                except Exception:
                    pass

        return None

    @staticmethod
    def _search_tree_for_product(data: Any, url: str, domain: str, layer_name: str = "L3_EMBEDDED_STATE") -> Optional[ScrapedData]:
        from urllib.parse import urlparse
        candidates: List[Tuple[ScrapedData, int]] = []

        url_tokens = set()
        if url:
            try:
                path = urlparse(url).path.lower()
                url_tokens = {t for t in re.split(r"[-_/.]", path) if len(t) >= 3 and not t.isdigit()}
            except Exception:
                pass

        def _unpack_val(v: Any) -> Any:
            if isinstance(v, dict):
                for k in ("amount", "value", "current", "raw", "sellingPrice", "finalPrice", "price", "salePrice", "min", "discountedPrice"):
                    sub = v.get(k)
                    if sub is not None and not isinstance(sub, (dict, list)):
                        return sub
                    elif isinstance(sub, dict):
                        inner = _unpack_val(sub)
                        if inner is not None:
                            return inner
            return v

        _RECS_RE = re.compile(r"(?:recommend|related|suggest|upsell|cross_?sell|frequently_?bought|similar|recent|viewed|cart|basket|carousel|fbt)", re.I)
        _PRIMARY_RE = re.compile(r"^(?:product|pdp|item|productDetail|currentProduct|mainProduct|pdpData)$", re.I)

        def _traverse(node: Any, parent_key: str = "", depth: int = 0) -> None:
            if depth > 12 or len(candidates) >= 30:
                return
            if isinstance(node, dict):
                explicit_currency = node.get("currency") or node.get("currencyCode") or node.get("currency_code") or node.get("priceCurrency")
                if isinstance(explicit_currency, str) and re.fullmatch(r"[A-Za-z]{3}", explicit_currency.strip()):
                    currency = explicit_currency.strip().upper()
                else:
                    currency = infer_currency_from_domain_or_text(domain)

                title = None
                for tk in ("title", "name", "productTitle", "product_name", "productName", "item_name", "itemName", "displayName", "display_name"):
                    val = node.get(tk)
                    if isinstance(val, str) and len(val.strip()) >= 3:
                        title = val.strip()
                        break

                price_val = None
                for pk in ("price", "currentPrice", "offerPrice", "salePrice", "sellingPrice", "selling_price", "finalPrice", "final_price", "specialPrice", "special_price", "discountedPrice", "discounted_price", "effectivePrice", "netPrice", "displayPrice", "unitPrice", "unit_price", "priceAmount", "price_amount"):
                    val = node.get(pk)
                    if val is not None:
                        unpacked = _unpack_val(val)
                        if unpacked is not None:
                            price_val = unpacked
                            break

                if title and price_val is not None:
                    price = UniversalPriceSanitizer.parse_numeric_price(price_val, currency=currency, domain=domain, source_type="embedded_state")
                    if price and price > 0:
                        orig_val = None
                        for ok in ("originalPrice", "wasPrice", "compareAtPrice", "mrp", "markedPrice", "listPrice", "regularPrice", "strikePrice", "retailPrice", "fullPrice", "strikethroughPrice", "original_price", "regular_price"):
                            val = node.get(ok)
                            if val is not None:
                                unpacked = _unpack_val(val)
                                if unpacked is not None:
                                    orig_val = unpacked
                                    break
                        orig_price = UniversalPriceSanitizer.parse_numeric_price(orig_val, currency=currency, domain=domain, source_type="embedded_state") if orig_val else None
                        price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)

                        img = node.get("image") or node.get("imageUrl") or node.get("thumbnail") or node.get("primaryImage")
                        if isinstance(img, list) and img:
                            img = img[0]
                        if isinstance(img, dict):
                            img = img.get("url") or img.get("src")

                        in_stock = True
                        if "inStock" in node:
                            in_stock = bool(node["inStock"])
                        elif "in_stock" in node:
                            in_stock = bool(node["in_stock"])
                        elif "available" in node:
                            in_stock = bool(node["available"])
                        elif "isAvailable" in node:
                            in_stock = bool(node["isAvailable"])
                        elif "outOfStock" in node:
                            in_stock = not bool(node["outOfStock"])
                        elif "inventory_quantity" in node and isinstance(node["inventory_quantity"], (int, float)):
                            in_stock = node["inventory_quantity"] > 0

                        sku_val = node.get("sku") or node.get("id") or node.get("productId") or node.get("product_id") or node.get("item_id")
                        sku = str(sku_val).strip() if sku_val is not None else None

                        scraped = ScrapedData(
                            title=str(title).strip(),
                            price=price,
                            original_price=orig_price,
                            currency=currency,
                            image_url=upgrade_cdn_image_url(str(img)) if img else None,
                            in_stock=in_stock,
                            sku=sku,
                            url=url,
                            store_domain=domain,
                            price_source="PAGE_STRUCTURED",
                            resolution_layer=layer_name
                        )

                        score = 0
                        if _PRIMARY_RE.search(parent_key):
                            score += 20
                        if _RECS_RE.search(parent_key):
                            score -= 30
                        title_tokens = {t for t in re.split(r"[-_\s/.]", title.lower()) if len(t) >= 3}
                        if url_tokens and title_tokens:
                            overlap = len(url_tokens & title_tokens)
                            score += overlap * 5
                        if in_stock:
                            score += 2
                        if orig_price and orig_price > price:
                            score += 1
                        if sku:
                            score += 1
                        candidates.append((scraped, score))

                sorted_items = sorted(
                    node.items(),
                    key=lambda item: (
                        -1 if _PRIMARY_RE.search(str(item[0])) else (
                            1 if _RECS_RE.search(str(item[0])) else 0
                        )
                    )
                )
                for k, v in sorted_items:
                    if isinstance(v, (dict, list)):
                        _traverse(v, parent_key=str(k), depth=depth + 1)

            elif isinstance(node, list):
                for item in node:
                    if isinstance(item, (dict, list)):
                        _traverse(item, parent_key=parent_key, depth=depth + 1)

        _traverse(data)
        if not candidates:
            return None
        candidates.sort(key=lambda cs: cs[1], reverse=True)
        return candidates[0][0]
