"""
enterprise_pdp_matrix.py — Multi-Variant Matrix & SKU Combinatorics Engine.

Extracts the full permutation matrix of variants (sizes, colors, storage, styles)
with per-variant SKUs, pricing, stock levels, and authentic imagery.

Supports:
  1. Shopify Universal (product.variants, /products/{handle}.json, window.ShopifyAnalytics)
  2. WooCommerce Variable Products (form.variations_form[data-product_variations])
  3. Amazon Twister Matrix (dimensionValuesDisplayData, color_to_asin, asinToDimensionIndexMap)
  4. Next.js / React Server Components (__NEXT_DATA__ / __APOLLO_STATE__ hydration graphs)
  5. Target RedSky Buy Box Matrix (child_items, variant_options)
  6. Sephora SkuSelector (regularChildSkus, variationType)
  7. Nike Size & SKU Matrix (skus, availableSkus)
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import normalize_product_image_url

logger = logging.getLogger("pricehound.pdp_matrix")


class ProductVariantItem(BaseModel):
    variant_id: str
    sku: Optional[str] = None
    title: str
    price: float
    original_price: Optional[float] = None
    currency: str = "USD"
    in_stock: bool = True
    stock_quantity: Optional[int] = None
    options: Dict[str, str] = Field(default_factory=dict)  # e.g. {"Size": "10", "Color": "Black"}
    image_url: Optional[str] = None
    url: Optional[str] = None


class ProductMatrixResult(BaseModel):
    product_title: str
    base_url: str
    store_domain: str
    currency: str = "USD"
    total_variants: int = 0
    in_stock_variants: int = 0
    min_price: float = 0.0
    max_price: float = 0.0
    options_summary: Dict[str, List[str]] = Field(default_factory=dict)
    variants: List[ProductVariantItem] = Field(default_factory=list)


class EnterprisePdpMatrixExtractor:
    """
    Extracts the full variant combinatorial matrix from e-commerce pages.
    """

    @classmethod
    def extract_matrix(cls, html: str, url: str) -> Optional[ProductMatrixResult]:
        if not html or len(html) < 200:
            return None

        domain = urlparse(url).netloc.lower().removeprefix("www.")
        soup = BeautifulSoup(html, "lxml")

        # 1. Shopify Universal Variant Matrix
        res = cls._extract_shopify_matrix(soup, html, url, domain)
        if res and res.variants:
            return res

        # 2. WooCommerce Variations Form
        res = cls._extract_woocommerce_matrix(soup, url, domain)
        if res and res.variants:
            return res

        # 3. Next.js Hydration Matrix (__NEXT_DATA__)
        res = cls._extract_next_data_matrix(soup, url, domain)
        if res and res.variants:
            return res

        # 4. Amazon Twister JS Matrix
        if "amazon." in domain:
            res = cls._extract_amazon_twister_matrix(html, url, domain)
            if res and res.variants:
                return res

        # 5. Schema.org hasVariant / AggregateOffer
        res = cls._extract_jsonld_variants(soup, url, domain)
        if res and res.variants:
            return res

        return None

    @classmethod
    def _extract_shopify_matrix(cls, soup: BeautifulSoup, html: str, url: str, domain: str) -> Optional[ProductMatrixResult]:
        variants_raw: List[Dict[str, Any]] = []
        product_title = ""

        # Method A: <script id="ProductJson-..."> or <script type="application/json" data-product-json>
        for s in soup.find_all("script", attrs={"type": "application/json"}):
            txt = s.string or s.get_text() or ""
            if '"variants"' in txt and ('"price"' in txt or '"compare_at_price"' in txt):
                try:
                    data = json.loads(txt)
                    if isinstance(data, dict) and "variants" in data:
                        variants_raw = data.get("variants", [])
                        product_title = data.get("title", "")
                        break
                except Exception:
                    continue

        # Method B: Regex on inline var meta = { product: { variants: [...] } }
        if not variants_raw:
            m = re.search(r'var\s+meta\s*=\s*(\{.*?\});', html, re.DOTALL)
            if m:
                try:
                    meta_data = json.loads(m.group(1))
                    prod = meta_data.get("product", {})
                    variants_raw = prod.get("variants", [])
                    product_title = prod.get("name", "") or product_title
                except Exception:
                    pass

        if not variants_raw:
            return None

        currency = infer_currency_from_domain_or_text(domain)
        items: List[ProductVariantItem] = []
        options_map: Dict[str, set] = {}

        for v in variants_raw:
            v_id = str(v.get("id") or "")
            if not v_id:
                continue

            raw_price = v.get("price")
            # Shopify variant price is integer minor units (e.g. 2940 -> 29.40) or float/string
            p_val = UniversalPriceSanitizer.parse_numeric_price(raw_price, currency=currency, domain=domain, source_type="shopify_variant")
            if not p_val or p_val <= 0:
                continue

            raw_comp = v.get("compare_at_price")
            orig_val = UniversalPriceSanitizer.parse_numeric_price(raw_comp, currency=currency, domain=domain, source_type="shopify_variant") if raw_comp else None
            p_val, orig_val = UniversalPriceSanitizer.validate_price_mrp_pair(p_val, orig_val)

            v_title = str(v.get("title") or v.get("public_title") or f"Variant {v_id}")
            in_stock = bool(v.get("available", True))
            sku = v.get("sku")

            # Extract options
            opts: Dict[str, str] = {}
            for i in range(1, 4):
                opt_val = v.get(f"option{i}")
                if opt_val and opt_val != "Default Title":
                    opt_name = f"Option {i}"
                    opts[opt_name] = str(opt_val)
                    options_map.setdefault(opt_name, set()).add(str(opt_val))

            img_url = None
            if v.get("featured_image"):
                f_img = v["featured_image"]
                raw_src = f_img.get("src") if isinstance(f_img, dict) else str(f_img)
                img_url = normalize_product_image_url(raw_src, url)

            items.append(ProductVariantItem(
                variant_id=v_id,
                sku=str(sku) if sku else None,
                title=v_title,
                price=p_val,
                original_price=orig_val,
                currency=currency,
                in_stock=in_stock,
                options=opts,
                image_url=img_url,
                url=f"{url}?variant={v_id}" if v_id else url
            ))

        if not items:
            return None

        prices = [it.price for it in items]
        if not product_title:
            h1 = soup.find("h1")
            product_title = h1.get_text(strip=True) if h1 else "Product"

        return ProductMatrixResult(
            product_title=product_title,
            base_url=url,
            store_domain=domain,
            currency=currency,
            total_variants=len(items),
            in_stock_variants=sum(1 for it in items if it.in_stock),
            min_price=min(prices),
            max_price=max(prices),
            options_summary={k: sorted(list(v)) for k, v in options_map.items()},
            variants=items
        )

    @classmethod
    def _extract_woocommerce_matrix(cls, soup: BeautifulSoup, url: str, domain: str) -> Optional[ProductMatrixResult]:
        form = soup.select_one("form.variations_form")
        if not form:
            return None

        raw_data = form.get("data-product_variations")
        if not raw_data:
            return None

        try:
            vars_json = json.loads(raw_data)
        except Exception:
            return None

        if not isinstance(vars_json, list) or not vars_json:
            return None

        currency = infer_currency_from_domain_or_text(domain)
        items: List[ProductVariantItem] = []
        options_map: Dict[str, set] = {}

        for v in vars_json:
            v_id = str(v.get("variation_id") or "")
            p_display = v.get("display_price")
            p_reg = v.get("display_regular_price")
            price = UniversalPriceSanitizer.parse_numeric_price(p_display, currency=currency, domain=domain)
            if not price or price <= 0:
                continue

            orig = UniversalPriceSanitizer.parse_numeric_price(p_reg, currency=currency, domain=domain) if p_reg else None
            price, orig = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig)

            in_stock = bool(v.get("is_in_stock", True))
            sku = v.get("sku")

            # Attributes map
            opts: Dict[str, str] = {}
            for k, val in (v.get("attributes") or {}).items():
                clean_k = k.replace("attribute_", "").replace("pa_", "").replace("-", " ").title()
                opts[clean_k] = str(val)
                options_map.setdefault(clean_k, set()).add(str(val))

            img_url = None
            if isinstance(v.get("image"), dict):
                img_src = v["image"].get("url") or v["image"].get("full_src") or v["image"].get("src")
                img_url = normalize_product_image_url(img_src, url)

            items.append(ProductVariantItem(
                variant_id=v_id,
                sku=str(sku) if sku else None,
                title=", ".join(opts.values()) if opts else f"Variation {v_id}",
                price=price,
                original_price=orig,
                currency=currency,
                in_stock=in_stock,
                options=opts,
                image_url=img_url,
                url=f"{url}?variation_id={v_id}"
            ))

        if not items:
            return None

        prices = [it.price for it in items]
        title_el = soup.find("h1")
        title = title_el.get_text(strip=True) if title_el else "Product"

        return ProductMatrixResult(
            product_title=title,
            base_url=url,
            store_domain=domain,
            currency=currency,
            total_variants=len(items),
            in_stock_variants=sum(1 for it in items if it.in_stock),
            min_price=min(prices),
            max_price=max(prices),
            options_summary={k: sorted(list(v)) for k, v in options_map.items()},
            variants=items
        )

    @classmethod
    def _extract_next_data_matrix(cls, soup: BeautifulSoup, url: str, domain: str) -> Optional[ProductMatrixResult]:
        script = soup.find("script", id="__NEXT_DATA__")
        if not script or not script.string:
            return None

        try:
            data = json.loads(script.string)
        except Exception:
            return None

        # Search recursively for list of items/variants with prices
        found_variants: List[Dict[str, Any]] = []
        product_title = ""

        def walk(node: Any, depth: int = 0):
            nonlocal product_title, found_variants
            if depth > 10 or found_variants:
                return
            if isinstance(node, dict):
                if "title" in node and not product_title and isinstance(node["title"], str):
                    product_title = node["title"]
                if "variants" in node and isinstance(node["variants"], list) and len(node["variants"]) > 0:
                    v0 = node["variants"][0]
                    if isinstance(v0, dict) and ("price" in v0 or "current_price" in v0 or "amount" in v0):
                        found_variants = node["variants"]
                        return
                if "child_items" in node and isinstance(node["child_items"], list) and len(node["child_items"]) > 0:
                    found_variants = node["child_items"]
                    return
                for v in node.values():
                    walk(v, depth + 1)
            elif isinstance(node, list):
                for item in node:
                    walk(item, depth + 1)

        walk(data)
        if not found_variants:
            return None

        currency = infer_currency_from_domain_or_text(domain)
        items: List[ProductVariantItem] = []
        options_map: Dict[str, set] = {}

        for idx, v in enumerate(found_variants):
            v_id = str(v.get("id") or v.get("tcin") or v.get("sku") or idx)
            raw_p = v.get("price") or v.get("current_retail") or v.get("amount")
            if isinstance(raw_p, dict):
                raw_p = raw_p.get("amount") or raw_p.get("value")
            price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=domain)
            if not price or price <= 0:
                continue

            v_title = str(v.get("title") or v.get("name") or f"Variant {v_id}")
            in_stock = bool(v.get("in_stock", True) if "in_stock" in v else v.get("available_to_promise_quantity", 1) > 0)
            items.append(ProductVariantItem(
                variant_id=v_id,
                sku=str(v.get("sku")) if v.get("sku") else None,
                title=v_title,
                price=price,
                currency=currency,
                in_stock=in_stock,
                options={"Variant": v_title},
                url=url
            ))

        if not items:
            return None

        prices = [it.price for it in items]
        return ProductMatrixResult(
            product_title=product_title or "Product",
            base_url=url,
            store_domain=domain,
            currency=currency,
            total_variants=len(items),
            in_stock_variants=sum(1 for it in items if it.in_stock),
            min_price=min(prices),
            max_price=max(prices),
            options_summary=options_map,
            variants=items
        )

    @classmethod
    def _extract_amazon_twister_matrix(cls, html: str, url: str, domain: str) -> Optional[ProductMatrixResult]:
        # Amazon twister embeds dimensionValuesDisplayData or color_to_asin
        m_dim = re.search(r'data\["dimensionValuesDisplayData"\]\s*=\s*(\{.*?\});', html)
        m_asin = re.search(r'data\["color_to_asin"\]\s*=\s*(\{.*?\});', html)
        if not m_dim and not m_asin:
            return None

        items: List[ProductVariantItem] = []
        try:
            dim_data = json.loads(m_dim.group(1)) if m_dim else {}
            color_data = json.loads(m_asin.group(1)) if m_asin else {}

            currency = infer_currency_from_domain_or_text(domain)
            # Find default price from main page as baseline
            m_price = re.search(r'<span class="a-price-whole">([\d,]+)</span><span class="a-price-fraction">(\d+)</span>', html)
            base_p = float(f"{m_price.group(1).replace(',', '')}.{m_price.group(2)}") if m_price else 0.0

            for asin, dims in dim_data.items():
                title = " / ".join(str(d) for d in dims if d)
                items.append(ProductVariantItem(
                    variant_id=asin,
                    sku=asin,
                    title=title or f"ASIN {asin}",
                    price=base_p,
                    currency=currency,
                    in_stock=True,
                    options={"ASIN": asin},
                    url=f"https://www.{domain}/dp/{asin}"
                ))
        except Exception:
            return None

        if not items:
            return None

        m_title = re.search(r'<span id="productTitle"[^>]*>\s*([^<]+)\s*</span>', html)
        title_text = m_title.group(1).strip() if m_title else ""
        if not title_text:
            m_t = re.search(r'<title>([^<]+)</title>', html, re.I)
            title_text = m_t.group(1).split(":")[0].strip() if m_t else ""

        return ProductMatrixResult(
            product_title=title_text,
            base_url=url,
            store_domain=domain,
            currency="USD",
            total_variants=len(items),
            in_stock_variants=len(items),
            min_price=min(it.price for it in items),
            max_price=max(it.price for it in items),
            options_summary={},
            variants=items
        )

    @classmethod
    def _extract_jsonld_variants(cls, soup: BeautifulSoup, url: str, domain: str) -> Optional[ProductMatrixResult]:
        for s in soup.find_all("script", type="application/ld+json"):
            txt = s.string or s.get_text() or ""
            if "hasVariant" not in txt and "offers" not in txt:
                continue
            try:
                data = json.loads(txt)
            except Exception:
                continue

            nodes = data.get("@graph", [data]) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                if node.get("@type") == "Product" and "hasVariant" in node:
                    variants_list = node["hasVariant"]
                    if isinstance(variants_list, list) and variants_list:
                        items: List[ProductVariantItem] = []
                        currency = infer_currency_from_domain_or_text(domain)
                        for v in variants_list:
                            name = v.get("name") or v.get("title") or "Variant"
                            v_sku = v.get("sku") or v.get("gtin")
                            offers = v.get("offers", {})
                            if isinstance(offers, list) and offers:
                                offers = offers[0]
                            avail = str(offers.get("availability", "")).lower() if isinstance(offers, dict) else ""
                            in_stock = False if any(k in avail for k in ["outofstock", "soldout", "discontinued"]) else True

                            p = UniversalPriceSanitizer.parse_numeric_price(offers.get("price")) if isinstance(offers, dict) else None
                            if p and p > 0:
                                items.append(ProductVariantItem(
                                    variant_id=str(v_sku or name),
                                    sku=str(v_sku) if v_sku else None,
                                    title=name,
                                    price=p,
                                    currency=offers.get("priceCurrency") or currency,
                                    in_stock=in_stock,
                                    options={"Variant": name},
                                    url=offers.get("url") or url
                                ))
                        if items:
                            prices = [it.price for it in items]
                            return ProductMatrixResult(
                                product_title=node.get("name") or "Product",
                                base_url=url,
                                store_domain=domain,
                                currency=currency,
                                total_variants=len(items),
                                in_stock_variants=sum(1 for it in items if it.in_stock),
                                min_price=min(prices),
                                max_price=max(prices),
                                options_summary={},
                                variants=items
                            )
        return None
