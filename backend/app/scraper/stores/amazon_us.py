import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.services.currency import explicit_currency
from app.scraper.parsers.amazon_us import third_party_offer_price


class AmazonUSParser(BaseStoreParser):
    """
    Dedicated selector-based parser for Amazon US (amazon.com).
    """

    def __init__(self):
        super().__init__(domain="amazon.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 0. Pre-emptively eliminate all recommendation carousels, similar items, and ads
        # to prevent phantom carousel price leakage
        for carousel_el in soup.select(
            "#sims-consolidated-1_feature_div, #sims-consolidated-2_feature_div, "
            "#dp-ads-center-promo_feature_div, #dp-ads-middle-promo_feature_div, "
            "#desktop-dp-sims_feature_div, [id*='carousel'], [class*='carousel'], "
            "[data-carousel-container], [id*='similarities'], [id*='sponsored'], "
            "[id*='recommendations'], #rhf, #session-replenishment-container, "
            "#bundle-builder_feature_div, div[data-component-type='s-feed-carousel']"
        ):
            carousel_el.decompose()

        # 1. Product Title
        if not data.title:
            title_el = soup.select_one("#productTitle, #title, span#title")
            if title_el:
                data.title = title_el.get_text(strip=True)

        # The location notice ("cannot be shipped to your selected delivery location", "no featured offers available") is a fact about the place the request came
        # from, not about stock (scraper/ship_signals.py): it is recorded apart and never turns into in_stock=False on its own.
        from app.scraper.ship_signals import location_notice_state, location_used_from_soup, third_party_only
        ships_to, no_offer = location_notice_state(soup)
        location_notice = ships_to is False or no_offer
        if ships_to is False:
            data.ships_to_location = False
        if location_notice:
            data.location_used = location_used_from_soup(soup)

        from app.scraper.stock_signals import has_active_purchase_control as has_cart_control, visible_text_contains

        def _real_oos(el) -> bool:
            return not location_notice or bool(re.search(r"currently unavailable|out of stock|back in stock|derzeit nicht|actuellement indisponible", el.get_text(" ", strip=True), re.I))

        # 1b. Stock Status Pre-Check: Do NOT extract prices if item is already unavailable
        avail_el = soup.select_one("#availability span, #availability, #availability_feature_div, div[id*='availability']")
        is_unavailable = False
        oos_keywords = [
            "currently unavailable",
            "out of stock",
            "temporarily out of stock",
            "available from these sellers",
            "we don't know when or if this item will be back in stock",
            "derzeit nicht verfügbar",
            "nicht auf lager",
            "momentan nicht verfügbar",
            "nicht lieferbar",
            "wir wissen nicht, wann oder ob dieser artikel wieder vorrätig sein wird",
            "zur zeit nicht verfügbar",
            "ausverkauft",
            "dieser artikel ist nicht verfügbar",
            "nicht verfügbar",
            "actuellement indisponible",
            "en rupture de stock",
            "épuisé",
            "nous ne savons pas quand cet article sera de nouveau approvisionné",
            "no disponible por el momento",
            "no disponible actualmente",
            "agotado",
            "attualmente non disponibile",
            "esaurito",
            "現在在庫切れです",
            "この商品は現在お取り扱いできません",
            "在庫切れ", "tijdelijk niet op voorraad", "momenteel niet verkrijgbaar", "niet leverbaar", "niet op voorraad", "no disponible temporalmente"
        ]
        if avail_el:
            avail_text = avail_el.get_text(separator=" ", strip=True).lower()
            if any(k in avail_text for k in oos_keywords):
                is_unavailable = True

        oos_box = soup.select_one("#outOfStock, #outOfStock_feature_div, [id*='outOfStock']")
        from app.scraper.ship_signals import buying_options_only
        if oos_box is not None and not buying_options_only(oos_box) and _real_oos(oos_box):
            is_unavailable = True
        if third_party_only(soup):
            is_unavailable = True          # no featured offer, other sellers' options only: the store's own statement about the item

        # "See All Buying Options" (no featured offer; other sellers exist) is not "unavailable": the words "currently unavailable" also sit in the page's scripts and hidden
        # templates, so the whole-page text check below only applies when the page offers no such control.
        see_all_el = soup.select_one("#buybox-see-all-buying-choices, [id*='see-all-buying-choices'], #buybox-see-all-buying-choices-announce")
        no_buybox = see_all_el is not None and not is_unavailable and not has_cart_control(soup)

        body_sample = soup.get_text(separator=" ").lower()
        if not no_buybox and ("we don't know when or if this item will be back in stock" in body_sample or "currently unavailable." in body_sample):
            has_cart = bool(soup.select_one("#add-to-cart-button, #buy-now-button, input[name='submit.add-to-cart'], #submit.buy-now, [name='submit.buy-now']"))
            if not has_cart:
                is_unavailable = True

        if is_unavailable:
            data.in_stock = False
            data.in_stock_known = True
            data.price = None
            data.original_price = None
        elif no_buybox:
            from app.scraper.ship_signals import mark_unknown_stock
            data.price = None
            data.original_price = None
            data.availability_detail = data.availability_detail or "no_featured_offer"
            mark_unknown_stock(data)
        elif not location_notice:
            primary = soup.select_one("#availability .primary-availability-message")
            if primary and primary.get_text(" ", strip=True).lower().rstrip(".") == "in stock" and visible_text_contains(primary, ["in stock"]):
                data.in_stock = True

        # 2. Authentic Selling Price (Prioritize .priceToPay / .apexPriceToPay scoped strictly to buybox)
        if not data.price and data.in_stock and not no_buybox:
            price_selectors = [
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
                "span[data-a-color='member'] span.a-offscreen",
                "#twisterContainer .twister-plus-buying-options-price-data .a-offscreen",
                "#twister-plus-price-data-price .a-offscreen",
            ]
            for sel in price_selectors:
                el = soup.select_one(sel)
                if el:
                    p = parse_numeric_price(el.get_text(strip=True))
                    if p:
                        data.price = p
                        stated = explicit_currency(el.get_text(" ", strip=True))   # the price's own text beats the domain's default currency
                        if stated:
                            data.currency = stated
                            data.displayed_offer = (p, stated)
                        data.winning_selector = f"amazon_dom:{sel}"
                        parent_el = el.parent or el
                        data.html_snapshot = str(parent_el)[:1500]
                        break

            if not data.price:
                # Fallback for empty .a-offscreen (e.g. international currency displays or A/B layouts)
                ptp = soup.select_one("#corePriceDisplay_desktop_feature_div .priceToPay, #apex_desktop .priceToPay, .priceToPay, #corePriceDisplay_desktop_feature_div .apexPriceToPay")
                if ptp:
                    whole = ptp.select_one(".a-price-whole")
                    fract = ptp.select_one(".a-price-fraction")
                    sym = ptp.select_one(".a-price-symbol")
                    if whole:
                        w_text = re.sub(r"[^\d]", "", whole.get_text(strip=True))
                        f_text = re.sub(r"[^\d]", "", fract.get_text(strip=True)) if fract else "00"
                        if w_text:
                            try:
                                data.price = float(f"{w_text}.{f_text}")
                                if sym:
                                    stated = explicit_currency(sym.get_text(strip=True))
                                    if stated:
                                        data.currency = stated
                                        data.displayed_offer = (data.price, stated)
                                data.winning_selector = "amazon_dom:.priceToPay"
                                data.html_snapshot = str(ptp)[:1500]
                            except ValueError:
                                pass
                if not data.price:
                    aok = soup.select_one("#apex-pricetopay-accessibility-label, [id*='pricetopay-accessibility-label']")
                    if aok:
                        p_aok = parse_numeric_price(aok.get_text(strip=True))
                        if p_aok and p_aok > 0:
                            data.price = p_aok
                            stated = explicit_currency(aok.get_text(" ", strip=True))
                            if stated:
                                data.currency = stated
                            data.winning_selector = "amazon_dom:accessibility-label"
                            data.html_snapshot = str(aok)[:1500]


        # 3. Original / List Price (MRP)
        if not data.original_price:
            list_selectors = [
                ".basisPrice .a-text-price span.a-offscreen",
                ".basisPrice .a-offscreen",
                "#corePriceDisplay_desktop_feature_div .basisPrice .a-offscreen",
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
        avail_el = soup.select_one("#availability span, #availability, #availability_feature_div, div[id*='availability']")
        if avail_el:
            avail_text = avail_el.get_text(separator=" ", strip=True).lower()
            if any(k in avail_text for k in [
                # English
                "currently unavailable",
                "out of stock",
                "temporarily out of stock",
                "available from these sellers",
                "we don't know when or if this item will be back in stock",
                # German (Amazon.de)
                "derzeit nicht verfügbar",
                "nicht auf lager",
                "momentan nicht verfügbar",
                "nicht lieferbar",
                "wir wissen nicht, wann oder ob dieser artikel wieder vorrätig sein wird",
                "zur zeit nicht verfügbar",
                "ausverkauft",
                "dieser artikel ist nicht verfügbar",
                "nicht verfügbar",
                # French (Amazon.fr)
                "actuellement indisponible",
                "en rupture de stock",
                "épuisé",
                "nous ne savons pas quand cet article sera de nouveau approvisionné",
                # Spanish (Amazon.es)
                "no disponible por el momento",
                "no disponible actualmente",
                "agotado",
                # Italian (Amazon.it)
                "attualmente non disponibile",
                "esaurito",
                # Japanese (Amazon.co.jp)
                "現在在庫切れです",
                "この商品は現在お取り扱いできません",
                "在庫切れ"
            ]):
                data.in_stock = False

        oos_box = soup.select_one("#outOfStock, #outOfStock_feature_div, [id*='outOfStock']")
        if oos_box is not None and not buying_options_only(oos_box) and _real_oos(oos_box) and data.availability_detail != "no_featured_offer":
            data.in_stock = False

        # If there is no buybox price AND no Add to Cart / Buy Now button, item is unpurchasable
        has_cart_button = bool(soup.select_one("#add-to-cart-button, #buy-now-button, input[name='submit.add-to-cart'], #submit.buy-now, [name='submit.buy-now']"))
        if not data.price and not has_cart_button and not location_notice and data.availability_detail != "no_featured_offer":      # "See All Buying Options": other sellers exist
            data.in_stock = False
            data.in_stock_known = True

        # Out-of-stock items must never carry phantom or promotional prices
        if not data.in_stock:
            data.in_stock_known = True
            data.price = None
            data.original_price = None
            offer = third_party_offer_price(soup)     # "1 option New X" from another seller: kept apart, never the listing's price
            if offer:
                data.other_offer_price = offer
                data.availability_detail = "third_party_only"

        # 7. Keepa-Grade Intelligence Enrichment (Buy Box, Fulfillment, BSR, Clip Coupons, Secondary Tiers)
        from app.scraper.amazon_intelligence import KeepaAmazonIntelligenceEngine
        KeepaAmazonIntelligenceEngine.enrich_amazon_data(soup, data, data.url or "")

