import logging
import re
from urllib.parse import urlparse
from datetime import datetime, timezone
from typing import Tuple, Optional
from sqlalchemy import select, or_
from app.scraper.provenance import witness_to_json
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode
from app.scraper import offer_details
from app.scraper.cascade import ScraperCascade
from app.services.matching import resolve_or_create_product
from app.services.store_registry import find_store_by_domain, extract_domain_from_url
from app.services.image_resolver import resolve_best_product_image, is_safe_url_host_async
from app.services.product_identity import infer_category_and_brand
from app.services.price_sanity import is_price_anomalous, recent_trusted_prices
from app.services.stock_events import note_stock
from app.services import variant_pin

logger = logging.getLogger("pricehound.service.ingestion")


class ProductIngestionService:
    @staticmethod
    async def get_or_create_store(db: AsyncSession, domain: str) -> Store:
        clean_domain = (domain or "").lower().removeprefix("www.").strip()
        stmt = select(Store).where(Store.domain == clean_domain)
        store = (await db.execute(stmt)).scalar_one_or_none()

        if not store:
            meta = find_store_by_domain(clean_domain)
            store = Store(
                name=meta["name"] if meta else clean_domain.title(),
                domain=clean_domain,
                slug=meta["slug"] if meta else clean_domain.replace(".", "-"),
                country=meta["country"] if meta else (CountryCode.IN if clean_domain.endswith(".in") else CountryCode.US),
                tier=meta["tier"] if meta else StoreTier.TIER_B,
                status=StoreStatus.UNVERIFIED,
                verified_product_count=0
            )
            db.add(store)
            await db.commit()
            await db.refresh(store)

        return store

    @staticmethod
    def infer_category_and_brand(title: str, domain: str = "") -> Tuple[str, Optional[str]]:
        return infer_category_and_brand(title, domain)

    @classmethod
    async def ingest_url(cls, db: AsyncSession, url: str) -> Tuple[Product, StoreProduct, str]:
        url = url.strip()
        if len(url) > 2048:
            raise ValueError("URL is too long.")
        domain = extract_domain_from_url(url)
        if not domain:
            raise ValueError("Could not parse valid store domain from URL.")
        # SSRF guard: only public http(s) hosts may be fetched (no localhost / private networks / cloud metadata).
        if not await is_safe_url_host_async(url):
            raise ValueError("URL must be a public http(s) product page; private or internal addresses are not allowed.")

        cascade = ScraperCascade()
        scraped_data, layer_used = await cascade.scrape(url)
        page_html = ""
        try:      # additive archive hook: the page the price was read from (task-local, so read here)
            from app.services import archive_hooks
            if archive_hooks.enabled() and scraped_data is not None and getattr(scraped_data, "price", None):
                page_html = archive_hooks.current_scrape_page(scraped_data)
        except Exception:
            logger.debug("archive page capture failed", exc_info=True)
        if scraped_data:
            from app.scraper.progress import report
            report("saving", "Saving the first reading")
        result = await cls.persist_scraped(db, url, domain, scraped_data, layer_used)
        try:
            from app.services import archive_hooks
            archive_hooks.note_page(result[0].id, result[1].url or url, page_html, layer=layer_used, kind="ingest", domain=domain)
        except Exception:
            logger.debug("archive page hook failed", exc_info=True)
        return result

    @classmethod
    async def persist_scraped(cls, db: AsyncSession, url: str, domain: str, scraped_data, layer_used: str) -> Tuple[Product, StoreProduct, str]:
        """
        Validates a scrape result and writes product / listing / history. Shared by every source (server scrape, browser extension), so they all get the
        same rules: no title or price -> nothing is stored; an implausible jump is flagged and never replaces the price; offer details and stock are
        stored only when the page stated them.
        """
        from app.services.stock_inference import assume_in_stock
        from app.services import data_hoard
        data_hoard.note_record(url, domain, scraped_data, layer_used)      # only when Store all scraped data is on
        assume_in_stock(scraped_data, domain)      # a clean page price with no unavailability signal is a purchasable item (owner's rule)
        has_valid_price = bool(
            scraped_data
            and (
                (scraped_data.price and scraped_data.price > 0)
                or (scraped_data.original_price and scraped_data.original_price > 0)
            )
        )
        # A page that states the item cannot be bought ("No featured offers", "Available soon") has no price to store, but a tracked listing must learn that
        # (keeping its old price as in stock was the Amazon.in bug). Only an existing listing is updated; nothing new is created without a price.
        if (scraped_data and scraped_data.title and len(scraped_data.title) >= 3 and not has_valid_price
                and getattr(scraped_data, "in_stock_known", False) and scraped_data.in_stock is False):
            canonical = scraped_data.resolved_url or url
            existing = (await db.execute(select(StoreProduct).where(or_(StoreProduct.url == url, StoreProduct.url == canonical)))).scalars().first()
            if existing is not None:
                existing.in_stock = False
                existing.stock_status = scraped_data.stock_status
                await note_stock(db, existing.id, False, getattr(scraped_data, "availability_detail", None))
                existing.availability_detail = getattr(scraped_data, "availability_detail", None)
                existing.other_offer_price = getattr(scraped_data, "other_offer_price", None)
                existing.scrape_layer_used = layer_used
                existing.scrape_error = None
                existing.price_source = getattr(scraped_data, "price_source", None)      # unknown stays None: no provenance label is invented
                existing.last_scraped_at = datetime.now(timezone.utc)
                await db.commit()
                await db.refresh(existing)
                product = (await db.execute(select(Product).where(Product.id == existing.product_id))).scalars().one()
                return product, existing, layer_used
        # "Cannot be shipped to your selected delivery location" is a fact about the place the page was rendered for, not stock: an existing listing learns it
        # (ships_to_location / location_used) and its stock and price are left exactly as they were.
        if (scraped_data and scraped_data.title and len(scraped_data.title) >= 3 and not has_valid_price
                and getattr(scraped_data, "ships_to_location", None) is False):
            canonical = scraped_data.resolved_url or url
            existing = (await db.execute(select(StoreProduct).where(or_(StoreProduct.url == url, StoreProduct.url == canonical)))).scalars().first()
            if existing is not None:
                existing.ships_to_location = False
                existing.location_used = getattr(scraped_data, "location_used", None)
                await db.commit()
                await db.refresh(existing)
                product = (await db.execute(select(Product).where(Product.id == existing.product_id))).scalars().one()
                return product, existing, layer_used
        if not scraped_data or not scraped_data.title or len(scraped_data.title) < 3 or not has_valid_price:
            raise ValueError(f"Scraper was blocked or unable to extract authentic price/title from {domain}.")

        # Only create the Store row once we hold real data (a blocked scrape must not leave an orphan store).
        store = await cls.get_or_create_store(db, domain)

        cat_inferred, brand_inferred = cls.infer_category_and_brand(scraped_data.title, domain)
        # Resolve authentic image
        image_url = await resolve_best_product_image(
            scraped_data.image_candidates or ([scraped_data.image_url] if scraped_data.image_url else [])
        )
        if not image_url:
            from app.services.image_resolver import resolve_fallback_product_image
            image_url = await resolve_fallback_product_image(scraped_data.title, brand_inferred)


        # An Amazon page is the same product page whatever its address adds (?th=1&psc=1, /ref=..., another title slug): the same store and the same ASIN is the
        # listing already tracked (the extension opened .../dp/B0FLL7CY91?th=1 and made a second "Xbox Series X" next to the one that held .../dp/B0FLL7CY91).
        same_asin_product = None
        # A listing this exact address already belongs to is that product's, whatever the page's title says (a German or shortened title used to match no product and
        # made a new, empty one next to the tracked product: the verifier and the extension both hit it).
        tracked_here = (await db.execute(select(StoreProduct).where(StoreProduct.store_id == store.id, or_(StoreProduct.url == url, StoreProduct.url == (scraped_data.resolved_url or url))).limit(1))).scalars().first()
        if tracked_here is not None:
            same_asin_product = (await db.execute(select(Product).where(Product.id == tracked_here.product_id))).scalars().first()
        asin_match = re.search(r"/(?:dp|gp/product)/([A-Za-z0-9]{10})(?:[/?]|$)", urlparse(url).path + "/")
        if same_asin_product is None and asin_match and "amazon." in domain:
            like = f"%/dp/{asin_match.group(1)}%"
            hit = (await db.execute(select(StoreProduct).where(StoreProduct.store_id == store.id, StoreProduct.url.ilike(like)).limit(1))).scalars().first()
            if hit is not None:
                same_asin_product = (await db.execute(select(Product).where(Product.id == hit.product_id))).scalars().first()
        if same_asin_product is not None:
            product, confidence = same_asin_product, 1.0
        else:
            product, confidence = await resolve_or_create_product(
                db=db,
                scraped_title=scraped_data.title,
                category=cat_inferred,
                brand=brand_inferred,
                gtin=getattr(scraped_data, "gtin", None),
                mpn=getattr(scraped_data, "mpn", None),
                image_url=image_url or scraped_data.image_url,
                image_candidates=scraped_data.image_candidates
            )

        try:      # additive archive hook: every image this store showed for the product, in its order (images/index.json: url, store, rank, hash)
            from app.services import archive_hooks
            archive_hooks.note_images(product.id, scraped_data.image_candidates or ([scraped_data.image_url] if scraped_data.image_url else []),
                                      store=domain, source="ingest", primary=image_url or scraped_data.image_url)
        except Exception:
            logger.debug("archive image hook failed", exc_info=True)

        # Check for existing StoreProduct listing (by URL or store_id + product_id pair)
        canonical_url = scraped_data.resolved_url or url
        # The address the person tracked may select a colour / capacity (?variant=, ?color=, an Amazon child ASIN); a page's own canonical link usually drops it.
        # Keep the tracked address in that case, so every later read opens the same variant.
        if scraped_data.resolved_url and scraped_data.resolved_url != url:
            tracked_id, canonical_id = variant_pin.identity(None, url), variant_pin.identity(None, scraped_data.resolved_url)
            if (tracked_id["params"] and tracked_id["params"] != canonical_id["params"]) or (tracked_id["asin"] and tracked_id["asin"] != canonical_id["asin"]):
                canonical_url = url
        stmt_sp = select(StoreProduct).where(
            or_(
                StoreProduct.url == url,
                StoreProduct.url == canonical_url,
                (StoreProduct.store_id == store.id) & (StoreProduct.product_id == product.id)
            )
        )
        listing = (await db.execute(stmt_sp)).scalars().first()

        # A page that states a price per size (Flight Club: $94 at 4.5, $150 at 9.5): the sizes it offers are remembered, and a listing pinned to a size takes THAT size's
        # price from the page's own data, whatever size the page happened to show first.
        size_prices = getattr(scraped_data, "size_prices", None)
        if listing is not None and size_prices:
            listing.variants_json = variant_pin.set_size_options(listing.variants_json, [v.get("label") or k for k, v in size_prices.items()])
            pinned = (variant_pin.read_pin(listing.variants_json) or {}).get("size")
            row = size_prices.get(pinned) if pinned else None
            if row and row.get("available") and row.get("price"):
                scraped_data.price = row["price"]
                scraped_data.selected_size = pinned
                if row.get("currency"):
                    scraped_data.currency = row["currency"]
                scraped_data.in_stock = True

        # Never the list price (MRP): a sold-out page that shows only "MRP 1999" used to overwrite a 1299 selling price, and the next in-stock read at 1299 became a fake 35% drop.
        effective_price = scraped_data.price if (scraped_data.price and scraped_data.price > 0) else 0.0

        # Evaluate price anomaly vs historic listing price
        is_anomalous = False
        currency_changed = bool(listing and scraped_data.currency and listing.currency and scraped_data.currency != listing.currency)      # INR on amazon.co.uk after GBP: new baseline, not a jump
        price_held = False
        if listing and not currency_changed and effective_price and is_price_anomalous(listing.current_price, effective_price, (recent := await recent_trusted_prices(db, listing.id))):
            # A jump is held until later readings CONFIRM it, by the same rule the scheduler uses (two consistent readings, three when it is far from the listing's median). Without this a
            # real 55% sale seen only by the browser stayed "held" for ever: five consistent readings never confirmed it.
            from app.services.price_sanity import is_confirmed_by_previous_reading, reference_price
            last_two = (await db.execute(
                select(PriceHistory).where(PriceHistory.store_product_id == listing.id).order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc()).limit(2)
            )).scalars().all()
            median_ref = reference_price(recent)
            far_from_median = bool(median_ref) and not (0.5 <= effective_price / median_ref <= 2.5)
            earlier = (last_two[1] if len(last_two) > 1 else None) if far_from_median else None
            if far_from_median and earlier is None:
                confirmed = False
            else:
                confirmed = is_confirmed_by_previous_reading(last_two[0] if last_two else None, effective_price, earlier)
            if confirmed:
                logger.info(f"[PriceSanity] Listing {listing.id}: {listing.current_price} -> {effective_price} confirmed by the earlier readings; accepted.")
            else:
                is_anomalous = True
                price_held = True
                logger.warning(f"[PriceSanity] Listing {listing.id} price jump from {listing.current_price} to {effective_price} flagged as FLAGGED_ANOMALY.")

        # A page that now shows another variant than the one this listing was tracked with is held exactly like an implausible jump: flagged, never stored as its price.
        v_state, v_why = ("confirmed", "")
        if listing:
            v_state, v_why = variant_pin.verdict(variant_pin.read_pin(listing.variants_json), scraped_data.title, canonical_url, getattr(scraped_data, "selected_size", None))
            if v_state == "mismatch":
                is_anomalous = True
                listing.variants_json = variant_pin.set_status(listing.variants_json, "mismatch", v_why)
                listing.scrape_error = f"Variant changed: {v_why}. The price of the tracked variant is kept."

        item_data_source = DataSource.FLAGGED_ANOMALY if is_anomalous else DataSource.SCRAPED_LIVE

        if not listing:
            listing = StoreProduct(
                product_id=product.id,
                store_id=store.id,
                url=canonical_url,
                current_price=effective_price or None,
                original_price=scraped_data.original_price,
                currency=scraped_data.currency or "USD",
                in_stock=scraped_data.in_stock,
                stock_status=getattr(scraped_data, "stock_status", None),
                data_source=item_data_source,
                scrape_layer_used=layer_used,
                price_source=getattr(scraped_data, "price_source", None),
                **{k: getattr(scraped_data, k, None) for k in offer_details.OFFER_DETAIL_FIELDS},
                price_corroboration=getattr(scraped_data, "price_corroboration", None),
                price_witness=witness_to_json(getattr(scraped_data, "price_witness", None)),
                variants_json=variant_pin.with_pin(getattr(scraped_data, "variants_json", None), scraped_data.title, canonical_url, getattr(scraped_data, "selected_size", None)),
                ships_to_location=getattr(scraped_data, "ships_to_location", None),
                location_used=getattr(scraped_data, "location_used", None),
                last_scraped_at=datetime.now(timezone.utc),
                rating=scraped_data.rating,
                review_count=scraped_data.review_count
            )
            db.add(listing)
            await db.commit()
            await db.refresh(listing)
            if getattr(scraped_data, "in_stock_known", True) and not scraped_data.in_stock:
                await note_stock(db, listing.id, False, getattr(scraped_data, "availability_detail", None))
                await db.commit()
        else:
            # An implausible jump is recorded (flagged) in the history but never replaces the listing's price.
            if effective_price and effective_price > 0 and not is_anomalous:
                listing.current_price = effective_price
                if scraped_data.currency:
                    listing.currency = scraped_data.currency      # the price and the currency it was read in always travel together
            variant_held = v_state == "mismatch"      # stock / list price of ANOTHER variant must not be applied either
            if price_held:
                listing.scrape_error = "Price change held for confirmation (implausible jump)"       # the same label the scheduler writes
            held = variant_held or price_held             # a held reading changes NOTHING about the listing: not its price, its list price, its stock, nor a restock alert
            if scraped_data.original_price and not held:
                listing.original_price = scraped_data.original_price
            if getattr(scraped_data, "in_stock_known", True) and not held:
                listing.in_stock = scraped_data.in_stock
                await note_stock(db, listing.id, scraped_data.in_stock, getattr(scraped_data, "availability_detail", None) if not scraped_data.in_stock else None)
            if not held:
                if getattr(scraped_data, "in_stock_known", True):
                    listing.stock_status = getattr(scraped_data, "stock_status", None) or listing.stock_status
                else:
                    listing.stock_status = listing.stock_status or "unknown"      # a silent read (no stock stated) never erases a known answer, e.g. the browser's "Currently unavailable"
            if not is_anomalous:
                listing.data_source = item_data_source
            if not variant_held:
                listing.scrape_layer_used = layer_used
            if not is_anomalous:
                offer_details.copy_to_listing(listing, scraped_data)
                listing.scrape_error = None      # a good reading (e.g. from the owner's browser) ends an earlier failure of the server's read
                listing.price_source = getattr(scraped_data, "price_source", None)
                listing.price_corroboration = getattr(scraped_data, "price_corroboration", None)
                listing.price_witness = witness_to_json(getattr(scraped_data, "price_witness", None))
                pin = variant_pin.read_pin(listing.variants_json)
                listing.variants_json = variant_pin.carry_pin(getattr(scraped_data, "variants_json", None) or listing.variants_json, listing.variants_json, v_state)
                if pin is None:
                    listing.variants_json = variant_pin.with_pin(listing.variants_json, scraped_data.title, canonical_url, getattr(scraped_data, "selected_size", None))
                elif v_state != "confirmed":
                    listing.variants_json = variant_pin.set_status(listing.variants_json, v_state, v_why)
            listing.last_scraped_at = datetime.now(timezone.utc)
            if not is_anomalous:
                listing.ships_to_location = getattr(scraped_data, "ships_to_location", None)       # a priced reading with no can't-ship notice clears an older one
                listing.location_used = getattr(scraped_data, "location_used", None) or listing.location_used
            if scraped_data.rating:
                listing.rating = scraped_data.rating
            if scraped_data.review_count is not None:     # 0 = the store shows no reviews; None = not read
                listing.review_count = scraped_data.review_count
            await db.commit()
            await db.refresh(listing)

        # Record Price History (a repeat of the same price within 30 minutes is the same reading, not a new one: the evidence rule counts readings)
        latest = (await db.execute(
            select(PriceHistory).where(PriceHistory.store_product_id == listing.id).order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc()).limit(1)
        )).scalars().first()
        is_repeat = bool(
            not is_anomalous      # a HELD reading is always recorded: the readings that follow it are what confirm (or refute) it
            and latest and latest.price == effective_price and latest.currency == (scraped_data.currency or "USD") and latest.data_source == item_data_source
            and latest.recorded_at is not None
            and (datetime.now(timezone.utc) - (latest.recorded_at if latest.recorded_at.tzinfo else latest.recorded_at.replace(tzinfo=timezone.utc))).total_seconds() < 1800
        )
        if effective_price and effective_price > 0 and not is_repeat:
            history = PriceHistory(
                store_product_id=listing.id,
                price=effective_price,
                currency=scraped_data.currency or "USD",
                data_source=item_data_source,
                recorded_at=datetime.now(timezone.utc)
            )
            db.add(history)
            await db.commit()

        try:      # the front picture first for the new / re-read product (a banner or a back-of-box card must not lead): background, own session
            from app.api.integrations import _spawn_background
            from app.services.image_front_pick import fix_product_in_background
            _spawn_background(fix_product_in_background(product.id))
        except Exception:
            logger.debug("front-picture check not scheduled", exc_info=True)
        return product, listing, layer_used
