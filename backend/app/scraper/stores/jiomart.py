import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class JioMartParser(BaseStoreParser):
    """
    Dedicated selector and state parser for JioMart India (jiomart.com).
    Extracts authentic titles, prices, MRPs, high-resolution CDN images, and stock availability
    from both the server-rendered HTML and the embedded Redux state (window.APP_DATA).
    """

    def __init__(self):
        super().__init__(domain="jiomart.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        # 1. Check window.APP_DATA Redux state
        idx = html.find("window.APP_DATA")
        if idx != -1:
            m = re.search(r"window\.APP_DATA\s*=\s*", html[idx:])
            if m:
                start_brace = idx + m.end()
                end_script = html.find("</script>", start_brace)
                blob = html[start_brace:end_script].rstrip().rstrip(";")
                blob_clean = re.sub(r":\s*undefined\b", ": null", blob)
                try:
                    dec = json.JSONDecoder()
                    state, _ = dec.raw_decode(blob_clean)
                    catalog = state.get("reduxData", {}).get("catalog", {})
                    pdp = catalog.get("product_details", {})
                    if pdp:
                        if not data.title:
                            data.title = pdp.get("display_name") or pdp.get("name")
                        medias = pdp.get("medias", [])
                        if isinstance(medias, list):
                            for med in medias:
                                if isinstance(med, dict) and med.get("url"):
                                    data.image_candidates.append(med["url"])
                        if data.image_candidates and not data.image_url:
                            data.image_url = data.image_candidates[0]
                except Exception:
                    pass

        # 2. Extract authentic prices from JioMart state blob using resilient patterns
        if not data.price:
            # Pattern A: Escaped JSON price fields
            m_esc = re.search(r'\\"(?:offer_price|base_price|unit_price)\\"\s*:\s*\{\s*\\"value\\"\s*:\s*\\"?([\d,]+(?:\.\d+)?)\\"?', html)
            if m_esc:
                p = parse_numeric_price(m_esc.group(1), currency="INR")
                if p:
                    data.price = p
                    data.currency = "INR"

        if not data.price:
            # Pattern B: Unescaped JSON price fields
            m_un = re.search(r'"(?:offer_price|base_price|unit_price|selling_price|final_price)"\s*:\s*\{\s*"value"\s*:\s*"?([\d,]+(?:\.\d+)?)"?', html)
            if m_un:
                p = parse_numeric_price(m_un.group(1), currency="INR")
                if p:
                    data.price = p
                    data.currency = "INR"

        if not data.price:
            # Pattern C: Plain numeric price keys
            m_plain = re.search(r'\\"(?:selling_price|final_price|mrp_price)\\"\s*:\s*\\"?([\d,]+(?:\.\d+)?)\\"?', html)
            if m_plain:
                p = parse_numeric_price(m_plain.group(1), currency="INR")
                if p:
                    data.price = p
                    data.currency = "INR"

        # 3. MRP / Original Price
        if not data.original_price and data.price:
            m_mrp = re.search(r'\\"(?:mrp|mrp_price)\\"\s*:\s*\{\s*\\"value\\"\s*:\s*\\"?([\d,]+(?:\.\d+)?)\\"?', html)
            if m_mrp:
                orig = parse_numeric_price(m_mrp.group(1), currency="INR")
                if orig and orig > data.price:
                    data.original_price = orig

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            t_el = soup.find("title")
            if t_el:
                title_txt = t_el.get_text(strip=True)
                title_clean = title_txt.split(" - JioMart")[0].replace("Buy ", "").split(" Online")[0]
                if len(title_clean) > 3:
                    data.title = title_clean

        if not data.price:
            for sel in (".jm-heading-xxs", ".price-box", ".final-price", ".offer-price", "[data-testid='price']"):
                el = soup.select_one(sel)
                if el:
                    p = parse_numeric_price(el.get_text(strip=True), currency="INR")
                    if p:
                        data.price = p
                        data.currency = "INR"
                        break

    def parse(self, html: str, url: str = "") -> ScrapedData:
        data = super().parse(html, url)
        if data.price:
            data.price_source = "PAGE_STRUCTURED"
            data.currency = data.currency or "INR"
        return data
