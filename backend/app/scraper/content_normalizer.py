"""
Universal E-Commerce Content Normalizer
Extracts structured technical specifications, noise-free Markdown descriptions,
multi-image galleries, and review metadata from raw e-commerce HTML and JSON-LD data.
Similar to Crawl4AI, Firecrawl, and Diffbot Product APIs.
"""

import re
import json
import logging
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup
from app.services.image_resolver import upgrade_cdn_image_url

logger = logging.getLogger("pricehound.content_normalizer")


class UniversalContentNormalizer:
    """
    Normalizes arbitrary e-commerce product pages into:
    1. Structured Key-Value Specifications Dictionary (e.g. RAM, GPU, Screen Size, Model #)
    2. Noise-Free Clean Markdown representation (descriptions, bullet features)
    3. High-Resolution Multi-Image Gallery
    4. Review and Seller Metadata
    """

    @staticmethod
    def extract_specs_from_soup(soup: BeautifulSoup) -> Dict[str, str]:
        specs: Dict[str, str] = {}

        # 1. Look for standard <table> with th/td or pairs of td
        for table in soup.find_all(["table", "dl"]):
            if table.name == "table":
                for row in table.find_all("tr"):
                    ths = row.find_all("th")
                    tds = row.find_all("td")
                    if ths and tds:
                        k = ths[0].get_text(" ", strip=True)
                        v = tds[0].get_text(" ", strip=True)
                        if k and v and len(k) < 60 and len(v) < 300:
                            specs[k] = v
                    elif len(tds) >= 2:
                        k = tds[0].get_text(" ", strip=True)
                        v = tds[1].get_text(" ", strip=True)
                        if k and v and len(k) < 60 and len(v) < 300:
                            specs[k] = v
            elif table.name == "dl":
                dts = table.find_all("dt")
                dds = table.find_all("dd")
                for dt, dd in zip(dts, dds):
                    k = dt.get_text(" ", strip=True)
                    v = dd.get_text(" ", strip=True)
                    if k and v and len(k) < 60 and len(v) < 300:
                        specs[k] = v

        # 2. Look for common specification list item patterns
        spec_containers = soup.select(
            "[class*='specification'], [class*='spec-'], [id*='specification'], [class*='tech-spec'], [class*='product-details']"
        )
        for container in spec_containers:
            for item in container.find_all(["li", "div", "p"]):
                text = item.get_text(" ", strip=True)
                if ":" in text and len(text) < 200:
                    k, v = text.split(":", 1)
                    k = k.strip()
                    v = v.strip()
                    if k and v and len(k) < 50 and len(v) < 250:
                        if k not in specs:
                            specs[k] = v

        return specs

    @staticmethod
    def extract_image_gallery(soup: BeautifulSoup, primary_img: Optional[str] = None) -> List[str]:
        images: List[str] = []
        if primary_img:
            upgraded = upgrade_cdn_image_url(primary_img)
            if upgraded:
                images.append(upgraded)

        selectors = [
            "img[data-src]",
            "img[data-zoom-image]",
            "img[data-old-hires]",
            "img[data-high-res-src]",
            "[class*='gallery'] img",
            "[class*='thumbnail'] img",
            "[id*='image-gallery'] img",
            "[data-testid*='product-image'] img"
        ]

        seen_urls = set(images)
        for sel in selectors:
            for img in soup.select(sel):
                raw_url = (
                    img.get("data-zoom-image")
                    or img.get("data-old-hires")
                    or img.get("data-high-res-src")
                    or img.get("data-src")
                    or img.get("src")
                )
                if raw_url and isinstance(raw_url, str) and not raw_url.startswith("data:"):
                    upgraded = upgrade_cdn_image_url(raw_url)
                    if upgraded and upgraded not in seen_urls and len(upgraded) > 12:
                        seen_urls.add(upgraded)
                        images.append(upgraded)
                        if len(images) >= 10:
                            break
            if len(images) >= 10:
                break

        return images

    @staticmethod
    def compile_clean_markdown(
        title: str,
        price: Optional[float],
        currency: str,
        soup: BeautifulSoup,
        specs: Dict[str, str],
        in_stock: bool = True
    ) -> str:
        md_lines = []
        md_lines.append(f"# {title}")
        md_lines.append("")
        
        price_str = f"{currency} {price:.2f}" if price else "Price Unavailable"
        stock_str = "🟢 In Stock" if in_stock else "🔴 Out of Stock"
        md_lines.append(f"**Price:** {price_str} | **Status:** {stock_str}")
        md_lines.append("")

        feature_containers = soup.select(
            "#feature-bullets, [class*='feature-bullets'], [class*='about-item'], [class*='key-features'], [class*='highlights']"
        )
        bullet_points = []
        for container in feature_containers:
            for li in container.find_all("li"):
                txt = li.get_text(" ", strip=True)
                if txt and len(txt) > 5 and not txt.startswith("http"):
                    bullet_points.append(txt)

        if bullet_points:
            md_lines.append("## 🌟 Key Features")
            for b in bullet_points[:12]:
                md_lines.append(f"- {b}")
            md_lines.append("")

        if specs:
            md_lines.append("## ⚙️ Technical Specifications")
            md_lines.append("| Specification | Value |")
            md_lines.append("| :--- | :--- |")
            for k, v in list(specs.items())[:20]:
                k_clean = k.replace("|", "\\|")
                v_clean = v.replace("|", "\\|")
                md_lines.append(f"| {k_clean} | {v_clean} |")
            md_lines.append("")

        desc_containers = soup.select(
            "#productDescription, [class*='product-description'], [class*='overview-text'], [class*='description']"
        )
        desc_text = ""
        for desc in desc_containers:
            txt = desc.get_text("\n\n", strip=True)
            if len(txt) > len(desc_text):
                desc_text = txt

        if desc_text:
            md_lines.append("## 📝 Product Overview")
            md_lines.append(desc_text[:2000])
            md_lines.append("")

        return "\n".join(md_lines)

    @classmethod
    def normalize_html_content(
        cls,
        html: str,
        title: str,
        price: Optional[float] = None,
        currency: str = "USD",
        in_stock: bool = True,
        primary_image: Optional[str] = None
    ) -> Dict[str, Any]:
        if not html:
            return {
                "title": title,
                "price": price,
                "currency": currency,
                "in_stock": in_stock,
                "specs": {},
                "images": [primary_image] if primary_image else [],
                "markdown": f"# {title}\n\n**Price:** {currency} {price or 0.0:.2f}"
            }

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "iframe", "noscript", "svg"]):
            tag.decompose()

        specs = cls.extract_specs_from_soup(soup)
        images = cls.extract_image_gallery(soup, primary_img=primary_image)
        markdown = cls.compile_clean_markdown(
            title=title,
            price=price,
            currency=currency,
            soup=soup,
            specs=specs,
            in_stock=in_stock
        )

        return {
            "title": title,
            "price": price,
            "currency": currency,
            "in_stock": in_stock,
            "specs": specs,
            "images": images,
            "markdown": markdown
        }


content_normalizer = UniversalContentNormalizer()
