import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.stock_signals import has_active_purchase_control, visible_text_contains
from app.services.image_resolver import upgrade_cdn_image_url


class NeweggParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "newegg.com"

    @staticmethod
    def _checked_pane_price(soup):
        """Return the current price, prior price and selected condition's pane together."""
        for pane in soup.select("div.product-buy-box div.product-pane"):
            radio = pane.select_one("input[name='product-buy-condition']")
            # A pane with a condition radio is the offer shown only when its radio is checked; a single-condition item has no radio at all.
            if radio is not None and not radio.has_attr("checked"):
                continue
            # An empty <span class="price-current"> sits in the same pane as a decoy: take the first node that spells out digits.
            el = next((c for c in pane.select("div[class^='price-current_'], li.price-current") if re.search(r"\d", c.get_text())), None)
            if el is None:
                if radio is None:
                    continue
                return None, None, None
            strong, sup = el.select_one("strong"), el.select_one("sup")
            if strong is not None:
                price = parse_numeric_price(f"${strong.get_text(strip=True)}{sup.get_text(strip=True) if sup else '.00'}")
            else:
                price = parse_numeric_price(el.get_text(strip=True))
            was_el = pane.select_one(".price-was-data")
            was = parse_numeric_price(was_el.get_text(strip=True)) if was_el else None
            return (price, was, pane) if price else (None, None, None)
        return None, None, None

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        soup = BeautifulSoup(html, "html.parser")

        # 1. Extract Primary Product Title (PDP or Search Card or OpenGraph)
        card_el = soup.select_one("div.item-cell, div.item-container")
        card_title_el = card_el.select_one("a.item-title") if card_el else None

        title_el = (
            soup.find("h1", class_="product-title")
            or soup.select_one("h1.product-title")
            or soup.select_one("div.product-wrap h1")
            or soup.select_one("div.product-pane h1")
            or card_title_el
            or soup.find("h1")
        )
        page_title = title_el.get_text(strip=True) if title_el else ""
        if not page_title or ("newegg" in page_title.lower() and len(page_title) < 15):
            if card_title_el:
                page_title = card_title_el.get_text(strip=True)
            else:
                og_t = soup.select_one("meta[property='og:title'], meta[name='twitter:title']")
                if og_t and og_t.get("content"):
                    page_title = re.sub(r"\s*[-|–]\s*Newegg.*$", "", og_t.get("content").strip(), flags=re.IGNORECASE)
                elif soup.title and soup.title.string:
                    page_title = re.sub(r"\s*[-|–]\s*Newegg.*$", "", soup.title.string.strip(), flags=re.IGNORECASE)


        # 2. Check JSON-LD but verify it matches the main product (not a sponsored item)
        jsonld_data = extract_schema_jsonld(html, url)
        if jsonld_data and jsonld_data.price and jsonld_data.price > 0:
            if not page_title or jsonld_data.title[:20].lower() in page_title.lower() or page_title[:20].lower() in jsonld_data.title.lower():
                jsonld_data.store_domain = "newegg.com"
                jsonld_data.resolution_layer = "layer2_newegg_jsonld"
                # Check for original price in DOM if missing
                if not jsonld_data.original_price:
                    strike_el = soup.select_one("div.product-pane .price-was, div.product-buy-box .price-was, .price-was")
                    if strike_el:
                        jsonld_data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
                return jsonld_data

        if not page_title:
            return None

        # 3. Strip all sponsored ads, recommendation carousels, and header/footer banners
        for ad in soup.select("div[class*='sponsored'], div[class*='recommend'], .header-banner, .footer-banner, #sponsored-products, .product-carousel, .item-sponsor, div[data-component='sponsored']"):
            ad.decompose()


        # 3b. The 2026 layout: the buy box has one pane per condition ("Buy Used" / "Buy New"), each with its own price in
        #     div.price-current_2026; the pane whose radio is checked is the offer being shown. (The old selectors below never match that class, and a
        #     page-wide reader then took "17 New from $344.99" or "available for $344.99 from a Top Rated seller", which are other sellers' offers.)
        pane_price, pane_was, pane = self._checked_pane_price(soup)
        if pane_price:
            price_, original_ = UniversalPriceSanitizer.validate_price_mrp_pair(pane_price, pane_was)
            result = ScrapedData(
                title=page_title, price=price_, original_price=original_, currency="USD", url=url, store_domain="newegg.com",
                resolution_layer="layer2_newegg_dom", winning_selector="newegg_dom:buybox-checked-pane",
            )
            radio = pane.select_one("input[name='product-buy-condition'][checked]")
            label = radio.find_parent("label") if radio else None
            if label:
                result.condition = {"buy new": "new", "buy used": "used", "buy refurbished": "refurbished"}.get(label.get_text(" ", strip=True).casefold())
            # The main purchase button is a sibling of the condition panes.
            # Each alternate seller or recommended item can have a separate button.
            actions = pane.find_parent(class_="product-buy-box").select_one("#ProductBuy")
            if actions:
                buy = has_active_purchase_control(actions)
                unavailable = visible_text_contains(actions, ("out of stock", "sold out", "auto notify", "currently unavailable"))
                if buy != unavailable:
                    result.in_stock = buy
            return result

        # 4. Target the Main Buy-Box Container strictly
        buybox_price_el = (
            soup.select_one("div.product-pane li.price-current")
            or soup.select_one("div.product-buy-box li.price-current")
            or soup.select_one("div#product-buy-box li.price-current")
            or soup.select_one("div.product-price li.price-current")
            or soup.select_one("div.product-pane .price-current")
            or soup.select_one("div.product-main .price-current")
            or soup.select_one("div.product-wrap .price-current")
            or soup.select_one(".product-price .price-current")
            or soup.select_one(".price-current")
        )

        price = None
        winning_selector = None
        html_snapshot = None

        if buybox_price_el:
            strong_el = buybox_price_el.select_one("strong")
            sup_el = buybox_price_el.select_one("sup")
            if strong_el:
                cents = sup_el.get_text(strip=True) if sup_el else ".00"
                full_str = f"${strong_el.get_text(strip=True)}{cents}"
                price = parse_numeric_price(full_str)
            else:
                price = parse_numeric_price(buybox_price_el.get_text(strip=True))

            if price:
                winning_selector = "newegg_dom:price-current"
                html_snapshot = str(buybox_price_el.parent or buybox_price_el)[:1000]

        # Fallback to OpenGraph / Meta Tag price if DOM was dynamic
        if not price:
            meta_price = soup.select_one("meta[property='og:price:amount'], meta[property='product:price:amount'], meta[itemprop='price']")
            if meta_price and meta_price.get("content"):
                price = parse_numeric_price(meta_price.get("content"))
                if price:
                    winning_selector = "meta:price"
                    html_snapshot = str(meta_price)[:500]

        if not price:
            return None

        # Original / Was Price
        strike_el = (
            soup.select_one("div.product-pane .price-was")
            or soup.select_one("div.product-buy-box .price-was")
            or soup.select_one(".price-was")
        )
        original_price = parse_numeric_price(strike_el.get_text(strip=True)) if strike_el else None

        # Main Product Image
        img_el = (
            soup.select_one("img.product-view-img-original")
            or soup.select_one(".mainSlide img")
            or soup.select_one("div.product-view-img-container img")
            or soup.select_one("meta[property='og:image']")
        )
        image_url = None
        if img_el:
            raw_src = img_el.get("src") or img_el.get("content")
            if raw_src:
                image_url = upgrade_cdn_image_url(raw_src)

        # Stock Status
        out_of_stock_el = soup.select_one("div.product-pane .flags-out-of-stock, div.product-buy-box .flags-out-of-stock")
        in_stock = not bool(out_of_stock_el)

        price, original_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, original_price)

        return ScrapedData(
            title=page_title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="newegg.com",
            resolution_layer="layer2_newegg_dom",
            winning_selector=winning_selector,
            html_snapshot=html_snapshot
        )

