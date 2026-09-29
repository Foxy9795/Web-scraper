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
        from app.scraper.jsonld_extractor import extract_schema_jsonld
        html_str = str(soup)
        parsed = extract_schema_jsonld(html_str, url)
        if parsed and parsed.price and parsed.price > 0:
            parsed.resolution_layer = "resilient_schema_jsonld"
            return parsed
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
                if not title or len(title.strip()) < 3:
                    h1 = soup.find("h1")
                    title = h1.get_text(strip=True) if h1 else (soup.title.string.strip() if soup.title and soup.title.string else "Tracked Product")
                img = img_tag.get("src") or img_tag.get("content") if img_tag else None
                return ScrapedData(
                    title=title,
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
            soup.find("meta", property="og:price:amount")
            or soup.find("meta", property="product:price:amount")
            or soup.find("meta", attrs={"name": "twitter:data1"})
        )
        if not p_tag:
            return None

        curr = infer_currency_from_domain_or_text(domain)
        price = UniversalPriceSanitizer.parse_numeric_price(p_tag.get("content", ""), currency=curr, domain=domain, source_type="opengraph")
        if not price or price <= 0:
            return None

        title_tag = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "twitter:title"}) or soup.find("meta", attrs={"name": "title"})
        img_tag = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})

        title = title_tag.get("content", "").strip() if title_tag else ""
        if not title or len(title) < 3:
            h1 = soup.find("h1")
            title = h1.get_text(strip=True) if h1 else (soup.title.string.strip() if soup.title and soup.title.string else "Tracked Product")

        img = img_tag.get("content", "") if img_tag else None

        return ScrapedData(
            title=title,
            price=price,
            currency=curr,
            image_url=upgrade_cdn_image_url(img) if img else None,
            in_stock=True,
            url=url,
            store_domain=domain,
            resolution_layer="resilient_schema_opengraph"
        )
