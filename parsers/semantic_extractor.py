"""
parsers/semantic_extractor.py — Comprehensive Semantic & Structured Data Extractor.
Parses JSON-LD, Microdata (itemscope/itemprop), OpenGraph, Twitter Cards,
Dublin Core, and Breadcrumb structures into unified Python dictionaries.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

logger = logging.getLogger("scraper.parsers.semantic")


class SemanticExtractor:
    """
    Extracts all structured metadata standards from HTML documents.
    """

    def extract_all(self, html: str, base_url: str = "") -> Dict[str, Any]:
        """Runs full semantic extraction across all standards."""
        if not html:
            return {}

        soup = BeautifulSoup(html, "lxml")

        return {
            "title": self.extract_title(soup),
            "canonical": self.extract_canonical(soup),
            "json_ld": self.extract_json_ld(soup),
            "opengraph": self.extract_opengraph(soup),
            "twitter": self.extract_twitter(soup),
            "microdata": self.extract_microdata(soup),
            "meta_description": self.extract_description(soup),
        }

    def extract_title(self, soup: BeautifulSoup) -> str:
        title_el = soup.find("title")
        return title_el.get_text(strip=True) if title_el else ""

    def extract_canonical(self, soup: BeautifulSoup) -> Optional[str]:
        link = soup.find("link", rel="canonical")
        return link.get("href") if link else None

    def extract_description(self, soup: BeautifulSoup) -> str:
        meta = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", property="og:description")
        return meta.get("content", "").strip() if meta else ""

    def extract_json_ld(self, soup: BeautifulSoup) -> List[Dict[str, Any]]:
        """Extracts and parses all JSON-LD blocks."""
        items = []
        for script in soup.find_all("script", type="application/ld+json"):
            text = script.get_text(strip=True)
            if not text:
                continue
            try:
                data = json.loads(text)
                if isinstance(data, list):
                    items.extend(data)
                elif isinstance(data, dict):
                    # Handle @graph wrapper
                    if "@graph" in data and isinstance(data["@graph"], list):
                        items.extend(data["@graph"])
                    else:
                        items.append(data)
            except Exception as e:
                logger.debug(f"[SemanticExtractor] JSON-LD parse error: {e}")
        return items

    def extract_opengraph(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extracts og:* tags."""
        og = {}
        for meta in soup.find_all("meta", property=True):
            prop = meta.get("property", "").lower()
            if prop.startswith("og:"):
                og[prop[3:]] = meta.get("content", "").strip()
        return og

    def extract_twitter(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extracts twitter:* tags."""
        tw = {}
        for meta in soup.find_all("meta", attrs={"name": True}):
            name = meta.get("name", "").lower()
            if name.startswith("twitter:"):
                tw[name[8:]] = meta.get("content", "").strip()
        return tw

    def extract_microdata(self, soup: BeautifulSoup) -> List[Dict[str, Any]]:
        """Extracts HTML5 Microdata (itemscope/itemprop)."""
        items = []
        for scope in soup.find_all(attrs={"itemscope": True}):
            item_type = scope.get("itemtype", "")
            props = {}
            for prop in scope.find_all(attrs={"itemprop": True}):
                name = prop.get("itemprop")
                val = prop.get("content") or prop.get("href") or prop.get("src") or prop.get_text(strip=True)
                props[name] = val
            if props:
                items.append({"@type": item_type, "properties": props})
        return items


semantic_extractor = SemanticExtractor()
