import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class AmazonINParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        d = extract_domain(domain_or_url)
        return d in ["amazon.in"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        # 1. Try JSON-LD first
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            if not data.in_stock:
                data.price = None
                data.original_price = None
                return data
            data.currency = "INR"
            data.store_domain = "amazon.in"
            data.resolution_layer = "layer2_amazon_in_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one(".a-price.a-text-price .a-offscreen, .basisPrice .a-offscreen, #corePriceDisplay_desktop_feature_div span.a-price.a-text-price span.a-offscreen")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            if data.price and data.original_price:
                data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
            return data

        soup = BeautifulSoup(html, "html.parser")

        # Pre-emptively eliminate all recommendation carousels, similar items, and ads
        for carousel_el in soup.select(
            "#sims-consolidated-1_feature_div, #sims-consolidated-2_feature_div, "
            "#dp-ads-center-promo_feature_div, #dp-ads-middle-promo_feature_div, "
            "#desktop-dp-sims_feature_div, [id*='carousel'], [class*='carousel'], "
            "[data-carousel-container], [id*='similarities'], [id*='sponsored'], "
            "[id*='recommendations'], #rhf, #session-replenishment-container, "
            "#bundle-builder_feature_div, div[data-component-type='s-feed-carousel']"
        ):
            carousel_el.decompose()

        # Stock Status Pre-Check
        avail_el = soup.select_one("#availability span, #availability, #availability_feature_div, div[id*='availability']")
        is_unavailable = False
        oos_keywords = [
            "currently unavailable", "out of stock", "temporarily out of stock",
            "available from these sellers", "we don't know when or if this item will be back in stock"
        ]
        if avail_el:
            avail_text = avail_el.get_text(separator=" ", strip=True).lower()
            if any(k in avail_text for k in oos_keywords):
                is_unavailable = True

        from app.scraper.ship_signals import location_notice_state, location_used_from_soup, third_party_only
        ships_to, no_offer = location_notice_state(soup)
        location_notice = ships_to is False or no_offer
        oos_box = soup.select_one("#outOfStock, #outOfStock_feature_div, [id*='outOfStock']")
        if oos_box is not None and (not location_notice or re.search(r"currently unavailable|out of stock|back in stock", oos_box.get_text(" ", strip=True), re.I)):
            is_unavailable = True
        if third_party_only(soup):
            is_unavailable = True

        body_sample = soup.get_text(separator=" ").lower()
        if "we don't know when or if this item will be back in stock" in body_sample or "currently unavailable." in body_sample:
            has_cart = bool(soup.select_one("#add-to-cart-button, #buy-now-button, input[name='submit.add-to-cart'], #submit.buy-now, [name='submit.buy-now']"))
            if not has_cart:
                is_unavailable = True

        title_el = soup.find(id="productTitle") or soup.find("h1", id="title")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        if location_notice and not is_unavailable:
            # The page only says where it was rendered for (cannot be shipped there / no featured offer): that is recorded, stock stays unknown, nothing is priced.
            return ScrapedData(title=title, price=None, original_price=None, currency="INR", url=url, store_domain="amazon.in", resolution_layer="layer2_amazon_dom",
                               ships_to_location=False if ships_to is False else None, location_used=location_used_from_soup(soup))

        if is_unavailable:
            return ScrapedData(
                title=title,
                price=None,
                original_price=None,
                currency="INR",
                in_stock=False,
                url=url,
                store_domain="amazon.in",
                resolution_layer="layer2_amazon_in_dom"
            )

        price_sels = [
            "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
            "#corePrice_desktop .priceToPay .a-offscreen",
            "#corePrice_desktop .apexPriceToPay .a-offscreen",
            "#apex_desktop .priceToPay .a-offscreen",
            "#apex_desktop .apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#corePrice_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#desktop_buybox .priceToPay .a-offscreen",
            "#desktop_buybox .a-price:not(.a-text-price) .a-offscreen",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            "#centerCol .priceToPay .a-offscreen",
            "#centerCol .a-price:not(.a-text-price) .a-offscreen",
        ]
        strike_sels = [
            ".a-price.a-text-price .a-offscreen",
            ".basisPrice .a-offscreen",
            "#priceblock_saleprice"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="INR",
            domain="amazon.in"
        )
        img_el = soup.find(id="landingImage")
        image_url = None
        if img_el:
            image_url = img_el.get("src") or img_el.get("data-old-hires")
            if image_url:
                image_url = re.sub(r"\._[A-Za-z0-9_,]+_\.", ".", image_url)

        # Stock Status Detection
        in_stock = True
        avail_el = soup.select_one("#availability span, #availability, #availability_feature_div, div[id*='availability']")
        if avail_el:
            avail_text = avail_el.get_text(strip=True).lower()
            if any(k in avail_text for k in [
                "currently unavailable",
                "out of stock",
                "temporarily out of stock",
                "available from these sellers",
                "we don't know when or if this item will be back in stock",
            ]):
                in_stock = False

        if oos_box is not None and (not location_notice or re.search(r"currently unavailable|out of stock|back in stock", oos_box.get_text(" ", strip=True), re.I)):
            in_stock = False

        has_cart_button = bool(soup.select_one("#add-to-cart-button, #buy-now-button, input[name='submit.add-to-cart'], #submit.buy-now"))
        if not price and not has_cart_button and not location_notice:
            in_stock = False

        if not in_stock:
            return ScrapedData(
                title=title,
                price=price if price and price > 0 else None,
                original_price=original_price,
                currency="INR",
                in_stock=False,
                image_url=image_url,
                url=url,
                store_domain="amazon.in",
                resolution_layer="layer2_amazon_in_dom"
            )

        if not price or price <= 0:
            return None

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="INR",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="amazon.in",
            resolution_layer="layer2_amazon_in_dom"
        )

