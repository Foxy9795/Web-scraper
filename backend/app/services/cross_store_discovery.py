import asyncio
import logging
import re
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone

from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.store import Store
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode
from app.scraper import offer_details
from app.scraper.search_scrapers import discover_cross_store_listings
from app.services.currency import convert_currency
from app.services.store_registry import clean_canonical_product_url, is_genuine_product_pdp_url

logger = logging.getLogger("pricehound.discovery")


_MISMATCH = object()


async def _verify_candidates(urls: List[str], product: Product, limit: int = 4, timeout: float = 75.0) -> Dict[str, Any]:
    """
    Reads each candidate's own product page through the normal scraper (same trust gate as a pasted link) so the stored listing carries a verified
    price, currency, stock and offer details instead of a search-card guess. Result per url: ScrapedData (verified), _MISMATCH (the page is a
    different product: drop it) or absent (page could not be read: the search-card values are kept, labelled as such).
    """
    from app.scraper.cascade import ScraperCascade
    from app.scraper.entity_matcher import is_exact_entity_match

    gate = asyncio.Semaphore(limit)
    out: Dict[str, Any] = {}

    async def one(url: str):
        async with gate:
            try:
                data, layer = await asyncio.wait_for(ScraperCascade().scrape(url), timeout)
            except Exception as exc:
                logger.debug(f"[Discovery verify] {url}: {exc}")
                return
        if not data or not data.price or data.price <= 0:
            return
        if data.title:
            _, same = is_exact_entity_match(product.title, data.title, product.brand)
            if not same:
                logger.info(f"[Discovery verify] page is a different product: '{data.title}' vs '{product.title}'")
                out[url] = _MISMATCH
                return
        data.resolution_layer = layer or getattr(data, "resolution_layer", None)
        out[url] = data

    await asyncio.gather(*(one(u) for u in urls))
    return out


async def auto_discover_competitors_for_product(db: AsyncSession, product_id: int) -> Dict[str, Any]:
    """
    Scans live competitor retailers for the given product across the 850-store catalog using
    dynamic vertical clustering, filters candidates with multi-metric title similarity, brand verification,
    and price bounds, and inserts authentic competitor listings into the database using native AsyncSession.
    Returns structured discovery results and scanning telemetry.
    """
    stmt_p = select(Product).where(Product.id == product_id)
    res_p = await db.execute(stmt_p)
    product = res_p.scalar_one_or_none()
    if not product:
        return {"new_listings": [], "telemetry": {}}

    # Get store products already tracked for this product
    stmt_sp = select(StoreProduct).where(StoreProduct.product_id == product_id)
    res_sp = await db.execute(stmt_sp)
    existing_store_products = res_sp.scalars().all()

    existing_store_ids = {sp.store_id for sp in existing_store_products}
    existing_domains = set()
    if existing_store_ids:
        stmt_s = select(Store).where(Store.id.in_(existing_store_ids))
        res_s = await db.execute(stmt_s)
        existing_stores = res_s.scalars().all()
        existing_domains = {s.domain.lower() for s in existing_stores}

    # Reference price for price sanity bounds (converted to USD for baseline comparison)
    ref_prices_usd = []
    for sp in existing_store_products:
        if sp.current_price and sp.current_price > 0:
            price_usd = convert_currency(sp.current_price, sp.currency, "USD")
            if price_usd is not None:      # a reference price in a currency with no exchange rate cannot serve as a USD baseline
                ref_prices_usd.append(price_usd)

    avg_ref_price_usd = (sum(ref_prices_usd) / len(ref_prices_usd)) if ref_prices_usd else None

    logger.info(f"Initiating cross-store live discovery for product #{product_id}: '{product.title}' (Brand: {product.brand})")

    candidates, telemetry = await discover_cross_store_listings(
        query=product.title,
        target_title=product.title,
        brand=product.brand or "",
        category=product.category or "",
        min_similarity=0.55,
        return_telemetry=True,
        known_asins={m.group(1) for sp in existing_store_products for m in [re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", sp.url or "")] if m},
    )

    # Canonicalize candidate URLs and purge search/tracking provenance parameters
    for item in candidates:
        if item.get("url"):
            item["url"] = clean_canonical_product_url(item["url"])

    # Fast existence check in SQL for candidate URLs only (avoids O(N) full-table RAM scan)
    candidate_urls = [item.get("url", "").strip() for item in candidates if item.get("url")]
    existing_urls = set()
    if candidate_urls:
        stmt_existing = select(StoreProduct.url).where(StoreProduct.url.in_(candidate_urls))
        existing_urls = {u.lower().strip() for u in (await db.execute(stmt_existing)).scalars().all()}

    new_discoveries = []

    pending_urls = []
    for item in candidates:
        u = clean_canonical_product_url((item.get("url") or "").strip())
        d = (item.get("domain") or "").lower().strip()
        if u and d and is_genuine_product_pdp_url(u) and u.lower() not in existing_urls and d not in existing_domains:
            pending_urls.append(u)
    verified = await _verify_candidates(pending_urls, product) if pending_urls else {}

    for item in candidates:
        domain = item.get("domain", "").lower().strip()
        pdp_url = clean_canonical_product_url(item.get("url", "").strip())

        if not domain or not pdp_url or not is_genuine_product_pdp_url(pdp_url):
            continue

        # Skip if this specific URL or domain is already tracked for this product
        if pdp_url.lower() in existing_urls or domain in existing_domains:
            continue

        store_name = item.get("store_name", domain)
        price = item.get("price", 0.0)
        orig_price = item.get("original_price")
        currency = item.get("currency", "USD")
        cand_title = item.get("title", "")
        rating = item.get("rating")
        review_count = item.get("review_count")

        ver = verified.get(pdp_url)
        if ver is _MISMATCH:
            continue
        if ver is not None:
            # The product page itself answered: its figures replace the search card's.
            price = ver.price
            orig_price = ver.original_price if ver.original_price and ver.original_price > price else None
            currency = ver.currency or currency
            rating = ver.rating or rating
            review_count = ver.review_count or review_count
            item["in_stock"] = ver.in_stock if getattr(ver, "in_stock_known", True) else item.get("in_stock", True)
            cand_title = ver.title or cand_title

        if not price or price <= 0 or not item.get("in_stock", True):
            continue

        # Strict Invariant Verification: Reject model/capacity/tier/suffix divergence
        if cand_title:
            from app.scraper.entity_matcher import is_exact_entity_match
            score, is_match = is_exact_entity_match(product.title, cand_title, product.brand)
            if not is_match:
                logger.info(f"[Discovery Strict Invariant Rejection] '{cand_title}' does not match target '{product.title}' (Score: {score})")
                continue

        # Price sanity check: For electronics/hardware with model numbers, tighten bounds to 0.35x - 2.5x
        if avg_ref_price_usd:
            cand_price_usd = convert_currency(price, currency, "USD")
            if cand_price_usd is None:
                # Its price cannot be set against the stored prices without an exchange rate, so the sanity bound cannot vouch for it: skip it.
                logger.info(f"Skipping candidate from {domain}: no exchange rate for {currency}, price cannot be checked against the stored listings")
                continue
            cat_lower = (product.category or "").lower()
            is_electronics = any(k in cat_lower for k in ["electron", "comput", "hardware", "cpu", "gpu", "phone", "tv", "audio"]) or any(k in product.title.lower() for k in ["ryzen", "intel", "rtx", "gtx", "radeon", "ddr5", "ddr4", "geforce"])
            min_ratio = 0.35 if is_electronics else 0.20
            max_ratio = 2.50 if is_electronics else 4.00
            if cand_price_usd < (min_ratio * avg_ref_price_usd) or cand_price_usd > (max_ratio * avg_ref_price_usd):
                logger.debug(f"Rejecting candidate from {domain} due to out-of-bounds price: ${cand_price_usd:.2f} vs ref ${avg_ref_price_usd:.2f} (bounds: {min_ratio}x - {max_ratio}x)")
                continue

        # Find or create store
        stmt_st = select(Store).where(Store.domain == domain)
        res_st = await db.execute(stmt_st)
        store = res_st.scalar_one_or_none()

        if not store:
            from app.services.store_registry import find_store_by_domain
            canonical = find_store_by_domain(domain)
            if canonical:
                store_name = canonical.get("name", store_name)
                country_code = canonical.get("country", CountryCode.US)
                store_tier = canonical.get("tier", StoreTier.TIER_B)
                slug = canonical.get("slug", domain.replace(".", "-"))
            else:
                store_tier = StoreTier.TIER_A if ("amazon" in domain or "walmart" in domain or "flipkart" in domain or "nike" in domain) else StoreTier.TIER_B
                country_code = CountryCode.IN if domain.endswith(".in") else (CountryCode.UK if domain.endswith(".uk") else CountryCode.US)
                slug = domain.replace(".", "-")

            store = Store(
                name=store_name,
                domain=domain,
                slug=slug,
                country=country_code,
                tier=store_tier,
                status=StoreStatus.SUPPORTED,
                verified_product_count=1,
            )
            db.add(store)
            await db.flush()
        else:
            store.verified_product_count = (store.verified_product_count or 0) + 1


        # Create StoreProduct listing
        store_product = StoreProduct(
            product_id=product.id,
            store_id=store.id,
            url=pdp_url,
            current_price=price,
            original_price=orig_price,
            currency=currency,
            in_stock=item.get("in_stock", True),
            data_source=DataSource.SCRAPED_LIVE,
            scrape_layer_used=(getattr(ver, "resolution_layer", None) if ver is not None else None) or "cross_store_discovery",
            price_source=(getattr(ver, "price_source", None) or "PAGE_DOM") if ver is not None else "SEARCH_CARD",
            stock_status=getattr(ver, "stock_status", None) if ver is not None else None,
            price_corroboration=getattr(ver, "price_corroboration", None) if ver is not None else None,
            rating=rating,
            review_count=review_count,
            last_scraped_at=datetime.now(timezone.utc),
        )
        if ver is not None:
            offer_details.copy_to_listing(store_product, ver)
        db.add(store_product)
        await db.flush()

        # Add initial PriceHistory entry
        price_history = PriceHistory(
            store_product_id=store_product.id,
            price=price,
            currency=currency,
            data_source=DataSource.SCRAPED_LIVE,
            scrape_layer=store_product.scrape_layer_used,
            recorded_at=datetime.now(timezone.utc),
        )
        db.add(price_history)

        existing_domains.add(domain)
        existing_urls.add(pdp_url.lower())

        new_discoveries.append({
            "store_name": store.name,
            "domain": store.domain,
            "price": price,
            "original_price": orig_price,
            "currency": currency,
            "url": pdp_url,
            "title": cand_title,
            "verified_on_product_page": ver is not None,
            "similarity_score": item.get("similarity_score", 0.0),
            "rating": rating,
            "review_count": review_count,
        })

    if new_discoveries:
        await db.commit()
        logger.info(f"Discovered and linked {len(new_discoveries)} new store listings for product #{product_id}")

    return {
        "new_listings": new_discoveries,
        "telemetry": telemetry,
    }
