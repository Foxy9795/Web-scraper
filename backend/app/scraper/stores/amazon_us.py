import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class AmazonUSParser(BaseStoreParser):
    """
    Dedicated selector-based parser for Amazon US (amazon.com).
    """

    def __init__(self):
        super().__init__(domain="amazon.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 1. Product Title
        if not data.title:
            title_el = soup.select_one("#productTitle, #title, span#title")
            if title_el:
                data.title = title_el.get_text(strip=True)

        # 2. Authentic Selling Price (Prioritize .priceToPay / .apexPriceToPay / non-.a-text-price)
        if not data.price:
            price_selectors = [
                "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
                "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
                "#corePrice_desktop .priceToPay .a-offscreen",
                "#corePrice_desktop .apexPriceToPay .a-offscreen",
                "span.a-price:not(.a-text-price) span.a-offscreen",
                "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen",
                "#corePrice_feature_div .a-price:not(.a-text-price) .a-offscreen",
                "#priceblock_dealprice",
                "#priceblock_ourprice",
            ]
            for sel in price_selectors:
                el = soup.select_one(sel)
                if el:
                    p = parse_numeric_price(el.get_text(strip=True))
                    if p:
                        data.price = p
                        data.winning_selector = f"amazon_dom:{sel}"
                        parent_el = el.parent or el
                        data.html_snapshot = str(parent_el)[:1500]
                        break

        # 3. Original / List Price (MRP)
        if not data.original_price:
            list_selectors = [
                ".basisPrice .a-text-price span.a-offscreen",
                "#corePriceDisplay_desktop_feature_div .a-text-price .a-offscreen",
                "span.a-price.a-text-price span.a-offscreen",
                "span[data-a-strike='true']",
                "span.a-text-strike",
                "#regularprice_savings td.priceBlockSavingsString",
                ".a-size-small.a-color-secondary.aok-align-center.basisPrice .a-offscreen",
                "#corePrice_desktop .a-text-price span.a-offscreen",
            ]
            for sel in list_selectors:
                list_el = soup.select_one(sel)
                if list_el:
                    orig = parse_numeric_price(list_el.get_text(strip=True))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                        break

            # Fallback 3b: Embedded JSON listPrice / basisPrice
            if not data.original_price:
                m_list = re.search(r'"(?:listPrice|basisPrice|suggestedRetailPrice)"\s*:\s*\{\s*"amount"\s*:\s*([\d.]+)', soup.text)
                if m_list:
                    orig = parse_numeric_price(m_list.group(1))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig

            # Fallback 3c: Savings Percentage extraction to compute list price
            if not data.original_price and data.price:
                m_pct = re.search(r'(\d+)%\s*off', soup.text, re.I)
                if not m_pct:
                    m_pct = re.search(r'"savingsPercentage"\s*:\s*(\d+)', soup.text)
                if m_pct:
                    pct = float(m_pct.group(1))
                    if 0 < pct < 90:
                        calc_orig = round(data.price / (1 - pct / 100), 2)
                        if calc_orig > data.price:
                            data.original_price = calc_orig

        # 4. Product Image
        if not data.image_url:
            img_el = soup.select_one("#landingImage, #imgBlkFront, #main-image")
            if img_el:
                data.image_url = img_el.get("data-old-hires") or img_el.get("src") or img_el.get("data-a-dynamic-image")
                if data.image_url:
                    data.image_candidates.append(data.image_url)

        # 5. Rating & Review Count
        if data.rating is None:
            rating_el = soup.select_one("#acrPopover span.a-icon-alt, span.a-icon-alt")
            if rating_el:
                m = re.search(r"([\d.]+)\s+out of", rating_el.get_text(strip=True))
                if m:
                    try:
                        data.rating = float(m.group(1))
                    except ValueError:
                        pass

        if data.review_count is None:
            reviews_el = soup.select_one("#acrCustomerReviewText, #acrCustomerReviewLink")
            if reviews_el:
                m = re.search(r"([\d,]+)", reviews_el.get_text(strip=True))
                if m:
                    try:
                        data.review_count = int(m.group(1).replace(",", ""))
                    except ValueError:
                        pass

        # 6. In-Stock Status
        avail_el = soup.select_one("#availability span, #availability")
        if avail_el:
            avail_text = avail_el.get_text(strip=True).lower()
            if (
                "currently unavailable" in avail_text
                or "out of stock" in avail_text
                or "temporarily out of stock" in avail_text
                or "available from these sellers" in avail_text
            ):
                data.in_stock = False
        elif soup.select_one("#outOfStock"):
            data.in_stock = False
