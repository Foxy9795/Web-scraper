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
from typing import Optional, Any
from bs4 import BeautifulSoup
from app.scraper.base_parser import ScrapedData
from app.scraper.shopify_variant import select_shopify_variant
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text

logger = logging.getLogger("pricehound.embedded_state_extractor")

# State blobs are often JavaScript object literals, not JSON (unquoted keys, single quotes, trailing commas, undefined): chompjs reads those.
_JS_ASSIGN_RE = re.compile(r"(?:window|self|globalThis)\.(__[A-Za-z0-9_]+__|[A-Za-z_]*(?:State|Data|Store|Config)[A-Za-z_]*)\s*=\s*(?=[\{\[])")
_JS_WINDOW = 600_000   # characters handed to the parser after an assignment


def _lenient_loads(raw: str):
    """json.loads, then chompjs for JS-literal syntax. Raises ValueError when neither can read it."""
    try:
        return json.loads(raw, strict=False)
    except ValueError:
        pass
    import chompjs   # declared in requirements.txt
    try:
        return chompjs.parse_js_object(raw)
    except ValueError:
        pass
    from json_repair import repair_json   # declared in requirements.txt: completes a truncated or slightly broken literal
    repaired = repair_json(raw, return_objects=True)
    if isinstance(repaired, (dict, list)) and repaired:
        return repaired
    raise ValueError("not JSON, not a JavaScript literal, and not repairable")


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

        # 7. Any window.<NAME> = {...} assignment, read as a JavaScript literal (balanced braces, not a regex guess)
        js_res = EmbeddedStateExtractor._extract_js_assignments(html, url, domain)
        if js_res and js_res.price and js_res.price > 0:
            return js_res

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
            data = _lenient_loads(payload)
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
                    data = _lenient_loads(raw)
                    prod = data.get("product", data)
                    if not isinstance(prod, dict):
                        continue

                    title = prod.get("title") or prod.get("name")
                    variant = select_shopify_variant(prod.get("variants"), url)
                    if variant is None:
                        continue
                    currency = prod.get("currency") or data.get("currency")
                    if not isinstance(currency, str) or not re.fullmatch("[A-Za-z]{3}", currency):
                        currency = infer_currency_from_domain_or_text(domain)
                    currency = currency.upper()
                    price = UniversalPriceSanitizer.parse_numeric_price(
                        variant.get("price"), currency=currency, domain=domain, source_type="shopify_variant")
                    orig_price = UniversalPriceSanitizer.parse_numeric_price(
                        variant.get("compare_at_price"), currency=currency, domain=domain, source_type="shopify_variant")
                    availability = variant.get("available")
                    sku = variant.get("sku")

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
                            in_stock=availability if isinstance(availability, bool) else True,
                            in_stock_known=isinstance(availability, bool),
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
        """Next.js App Router flight data (self.__next_f): see scraper/rsc_flight_decoder.py. Only a product matching the page's own title is accepted."""
        from app.scraper.rsc_flight_decoder import decode_product
        if "__next_f" not in html:
            return None
        soup = BeautifulSoup(html, "lxml")
        og = soup.find("meta", attrs={"property": "og:title"})
        h1 = soup.find("h1")
        page_title = (og.get("content") if og else "") or (h1.get_text(" ", strip=True) if h1 else "") or (soup.title.get_text(" ", strip=True) if soup.title else "")
        return decode_product(html, page_title, url, domain, infer_currency_from_domain_or_text(domain))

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
                logger.debug("embedded_state_extractor._extract_window_state: ignored error", exc_info=True)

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
                logger.debug("embedded_state_extractor._extract_window_state: ignored error", exc_info=True)

        return None

    @staticmethod
    def _extract_js_assignments(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        try:
            import chompjs
        except ImportError:
            return None
        tried = 0
        for m in _JS_ASSIGN_RE.finditer(html):
            if tried >= 8:
                break
            chunk = html[m.end(): m.end() + _JS_WINDOW]
            if "price" not in chunk[:_JS_WINDOW].lower():
                continue
            tried += 1
            try:
                data = chompjs.parse_js_object(chunk)
            except Exception:
                continue
            res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain, "L3_EMBEDDED_JS_LITERAL")
            if res:
                return res
        return None

    @staticmethod
    def _extract_spa_bags(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        patterns = [
            (r"window\.__INITIAL_STATE__\s*=\s*(\{[\s\S]+?\});\s*(?:window\.|</script>)", "L3_EMBEDDED_INITIAL_STATE"),
            (r"window\.__PRELOADED_STATE__\s*=\s*(\{[\s\S]+?\});\s*(?:window\.|</script>)", "L3_EMBEDDED_PRELOADED"),
            (r"window\.__APOLLO_STATE__\s*=\s*(\{[\s\S]+?\});\s*(?:window\.|</script>)", "L3_EMBEDDED_APOLLO"),
            (r"window\.__REDUX_STATE__\s*=\s*(\{[\s\S]+?\});\s*(?:window\.|</script>)", "L3_EMBEDDED_REDUX"),
        ]
        for pat, layer in patterns:
            m = re.search(pat, html)
            if not m:
                continue
            try:
                data = _lenient_loads(m.group(1))
                res = EmbeddedStateExtractor._search_tree_for_product(data, url, domain, layer)
                if res:
                    return res
            except Exception:
                continue

        soup = BeautifulSoup(html, "lxml")
        for script in soup.find_all("script", type=lambda t: t and "json" in t.lower()):
            sid = str(script.get("id") or script.get("data-hid") or "").lower()
            if not any(k in sid for k in ("product", "pdp", "shopify-features", "json-raw")):
                continue
            raw = script.string or script.get_text()
            if not raw or "price" not in raw.lower():
                continue
            try:
                data = _lenient_loads(raw)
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
                                    title = h1.get_text(strip=True) if h1 else ""   # unknown stays unknown: the trust gate rejects a result without a real title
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
                    logger.debug("embedded_state_extractor._extract_platform_dom_data: ignored error", exc_info=True)

        return None

    @staticmethod
    def _money_amount(value: Any) -> tuple:
        """
        (amount, currency or None) of a money OBJECT such as Drupal Commerce's {"number": "65.00", "currencyCode": "USD"} or {"amount": 12.5, "currency": "EUR"}.
        Only major-unit keys are read: minor-unit shapes (centAmount, "cents") are not an amount in the page's currency and stay unread. A plain scalar is returned as is.
        """
        if not isinstance(value, dict):
            return value, None
        code = next((str(value[k]).strip().upper() for k in ("currencyCode", "currency_code", "currency", "priceCurrency") if isinstance(value.get(k), str)), None)
        if code is not None and not re.fullmatch(r"[A-Z]{3}", code):
            code = None
        for key in ("number", "amount", "value"):
            if value.get(key) is not None and not isinstance(value[key], (dict, list)):
                return value[key], code
        return None, code

    @staticmethod
    def _search_tree_for_product(data: Any, url: str, domain: str, layer_name: str = "L3_EMBEDDED_STATE") -> Optional[ScrapedData]:
        currency = infer_currency_from_domain_or_text(domain)

        if isinstance(data, dict):
            title = data.get("title") or data.get("name") or data.get("productTitle")
            price_val = data.get("price") or data.get("currentPrice") or data.get("offerPrice") or data.get("salePrice")
            price_val, money_currency = EmbeddedStateExtractor._money_amount(price_val)
            if money_currency:
                currency = money_currency   # the record states its own currency; the domain guess is only for records that do not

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
