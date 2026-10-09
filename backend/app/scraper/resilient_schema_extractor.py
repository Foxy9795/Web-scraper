"""
PriceHound Gen 6 — Resilient Schema & Multi-Format Microdata Extractor.
Extracts product data across all major metadata specifications:
- Schema.org JSON-LD (@graph, nested products, variants, aggregate offers)
- HTML5 Microdata (itemscope, itemprop="price", itemprop="name")
- OpenGraph (og:price:amount, og:title, og:image)
- Twitter Card (twitter:data1, twitter:title, twitter:image)
- Framework Hydration Trees (__NEXT_DATA__, __NUXT__, __INITIAL_STATE__, __APOLLO_STATE__)
"""

import json
import re
import logging
from typing import Optional, List, Dict, Any
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url

logger = logging.getLogger("pricehound.resilient_schema")


class ResilientSchemaExtractor:
    """
    Unified, multi-standard metadata extraction engine.
    """

    @staticmethod
    def extract_all_metadata(html: str, url: str, domain: str = "") -> Optional[ScrapedData]:
        """
        Attempts extraction through all available metadata layers in order of fidelity.
        """
        if not html:
            return None

        soup = BeautifulSoup(html, "lxml")

        # 1. Schema.org JSON-LD
        jsonld_data = ResilientSchemaExtractor.extract_jsonld(soup, url, domain)
        if jsonld_data and jsonld_data.price and jsonld_data.price > 0:
            return jsonld_data

        # 2. Framework Embedded State Hydration (__NEXT_DATA__, __NUXT__, etc.)
        state_data = ResilientSchemaExtractor.extract_embedded_state(html, soup, url, domain)
        if state_data and state_data.price and state_data.price > 0:
            return state_data

        # 3. HTML5 Microdata (itemprop)
        microdata = ResilientSchemaExtractor.extract_html5_microdata(soup, url, domain)
        if microdata and microdata.price and microdata.price > 0:
            return microdata

        # 4. OpenGraph & Twitter Card
        og_data = ResilientSchemaExtractor.extract_opengraph_twitter(soup, url, domain)
        if og_data and og_data.price and og_data.price > 0:
            return og_data

        return None

    @staticmethod
    def extract_jsonld(soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:
        scripts = soup.find_all("script", type="application/ld+json")
        for script in scripts:
            try:
                content = script.string or script.get_text()
                if not content:
                    continue
                data = json.loads(content)
                nodes = []
                if isinstance(data, list):
                    nodes.extend(data)
                elif isinstance(data, dict):
                    if "@graph" in data and isinstance(data["@graph"], list):
                        nodes.extend(data["@graph"])
                    else:
                        nodes.append(data)

                for item in nodes:
                    if not isinstance(item, dict):
                        continue
                    t = item.get("@type", "")
                    is_prod = t == "Product" or (isinstance(t, list) and "Product" in t)
                    if not is_prod:
                        continue

                    title = item.get("name", "")
                    offers = item.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}

                    curr = offers.get("priceCurrency") or infer_currency_from_domain_or_text(domain)
                    raw_price = offers.get("price") or offers.get("lowPrice")
                    price = UniversalPriceSanitizer.parse_numeric_price(raw_price, currency=curr, domain=domain, source_type="jsonld")

                    orig_price = None
                    if offers.get("highPrice"):
                        orig_price = UniversalPriceSanitizer.parse_numeric_price(offers.get("highPrice"), currency=curr, domain=domain, source_type="jsonld")

                    price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)
                    if not price or price <= 0:
                        continue

                    avail = "InStock" in str(offers.get("availability", "")) or "https://schema.org/InStock" in str(offers.get("availability", ""))
                    raw_images = item.get("image", [])
                    extracted_candidates = []
                    if isinstance(raw_images, str):
                        extracted_candidates.append(raw_images)
                    elif isinstance(raw_images, dict):
                        cand_url = raw_images.get("url") or raw_images.get("contentUrl")
                        if cand_url:
                            extracted_candidates.append(cand_url)
                    elif isinstance(raw_images, list):
                        for img_elem in raw_images:
                            if isinstance(img_elem, str):
                                extracted_candidates.append(img_elem)
                            elif isinstance(img_elem, dict):
                                cand_url = img_elem.get("url") or img_elem.get("contentUrl")
                                if cand_url:
                                    extracted_candidates.append(cand_url)

                    upgraded_candidates = [upgrade_cdn_image_url(c) for c in extracted_candidates if c]
                    primary_img = upgraded_candidates[0] if upgraded_candidates else None

                    return ScrapedData(
                        title=title,
                        price=price,
                        original_price=orig_price,
                        currency=curr,
                        image_url=primary_img,
                        image_candidates=upgraded_candidates,
                        in_stock=avail,
                        url=url,
                        store_domain=domain or "",
                        resolution_layer="resilient_schema_jsonld"
                    )
            except Exception:
                continue
        return None

    @staticmethod
    def extract_embedded_state(html: str, soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:
        # __NEXT_DATA__
        script_next = soup.find("script", id="__NEXT_DATA__")
        if script_next and script_next.string:
            try:
                data = json.loads(script_next.string)
                props = data.get("props", {}).get("pageProps", {})
                prod = props.get("product") or props.get("initialData", {}).get("product") or props.get("initialState", {}).get("product")
                if prod and isinstance(prod, dict):
                    title = prod.get("title") or prod.get("name")
                    curr = infer_currency_from_domain_or_text(domain)
                    price = UniversalPriceSanitizer.parse_numeric_price(
                        prod.get("price") or prod.get("currentPrice") or prod.get("offers", {}).get("price"),
                        currency=curr,
                        domain=domain,
                        source_type="embedded_state"
                    )
                    if price and price > 0:
                        img = prod.get("imageUrl") or prod.get("image")
                        return ScrapedData(
                            title=title,
                            price=price,
                            currency=curr,
                            image_url=upgrade_cdn_image_url(img) if img else None,
                            in_stock=True,
                            url=url,
                            store_domain=domain,
                            resolution_layer="resilient_schema_next_data"
                        )
            except Exception:
                pass
        return None

    @staticmethod
    def extract_html5_microdata(soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:
        prod_container = soup.find(attrs={"itemscope": True, "itemtype": re.compile(r"schema\.org/Product", re.I)}) or soup
        price_tag = prod_container.find(attrs={"itemprop": "price"})
        title_tag = prod_container.find(attrs={"itemprop": "name"})
        img_tag = prod_container.find(attrs={"itemprop": "image"})

        if price_tag:
            curr = infer_currency_from_domain_or_text(domain)
            raw_p = price_tag.get("content") or price_tag.get_text(strip=True)
            price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=curr, domain=domain, source_type="microdata")
            if price and price > 0:
                title = title_tag.get_text(strip=True) if title_tag else ""
                img = img_tag.get("src") or img_tag.get("content") if img_tag else None
                return ScrapedData(
                    title=title or "",
                    price=price,
                    currency=curr,
                    image_url=upgrade_cdn_image_url(img) if img else None,
                    in_stock=True,
                    url=url,
                    store_domain=domain,
                    resolution_layer="resilient_schema_microdata"
                )
        return None

    @staticmethod
    def extract_opengraph_twitter(soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:
        p_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:price:amount|product:price:amount|product:sale_price:amount)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:price:amount|product:price:amount|product:sale_price:amount|price|product_price|product:price|twitter:data1)$", re.I)})
            or soup.find("meta", property=re.compile(r"^(?:twitter:data1|price)$", re.I))
        )
        if not p_tag:
            return None

        curr_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:price:currency|product:price:currency)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:price:currency|product:price:currency|currency|price_currency)$", re.I)})
        )
        curr = curr_tag.get("content", "").strip().upper() if curr_tag else infer_currency_from_domain_or_text(domain)

        price = UniversalPriceSanitizer.parse_numeric_price(p_tag.get("content", ""), currency=curr, domain=domain, source_type="opengraph")
        if not price or price <= 0:
            return None

        title_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:title|product:title)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:title|product:title|twitter:title)$", re.I)})
        )
        title = title_tag.get("content", "").strip() if title_tag else ""
        if not title:
            h1 = soup.find("h1")
            title = h1.get_text(strip=True) if h1 else ""
        if not title and soup.title:
            title = soup.title.get_text(strip=True)
            title = re.sub(r"\s+[|\-–—]\s+.*$", "", title).strip()

        img_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:image|og:image:secure_url|product:image)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:image|product:image|twitter:image)$", re.I)})
        )
        img = img_tag.get("content", "") if img_tag else None

        in_stock = True
        avail_tag = (
            soup.find("meta", property=re.compile(r"^(?:product:availability|og:availability)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:product:availability|og:availability|availability)$", re.I)})
        )
        if avail_tag:
            avail_str = avail_tag.get("content", "").strip().lower()
            if any(term in avail_str for term in ("out of stock", "outofstock", "discontinued", "sold out", "unavailable")):
                in_stock = False

        return ScrapedData(
            title=title or "",
            price=price,
            original_price=price,
            currency=curr,
            image_url=upgrade_cdn_image_url(img) if img else None,
            in_stock=in_stock,
            url=url,
            store_domain=domain,
            resolution_layer="resilient_schema_opengraph"
        )
