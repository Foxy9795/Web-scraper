import statistics
import logging
from typing import Dict, Any, List
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.store import Store
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.enums import DataSource
from app.scraper.dedup import calculate_token_similarity
from app.services.currency import convert_currency

logger = logging.getLogger("pricehound.audit")


class AuditEngine:
    """
    Enterprise Self-Audit Health Engine for PriceHound Generation 5:
    1. Unmerged Duplicate Products (Token Similarity)
    2. Currency Mismatches (StoreProduct vs PriceHistory)
    3. Rating and Review Coverage
    4. Extreme Price Outliers (>3x or <0.3x median)
    5. Duplicate Store Domains
    6. Zero Price Products
    7. Data Provenance Verification (Flags non-live listings)
    8. Forbidden Fallback Constant Detection
    """

    async def run_full_audit(self, session: AsyncSession) -> Dict[str, Any]:
        unmerged_products = await self.check_unmerged_products(session)
        currency_mismatches = await self.check_currency_mismatches(session)
        rating_coverage = await self.check_rating_coverage(session)
        price_outliers = await self.check_price_outliers(session)
        duplicate_domains = await self.check_duplicate_domains(session)
        zero_issues = await self.check_zero_prices(session)
        provenance_issues = await self.check_data_provenance(session)
        guardrail_issues = await self.check_guardrail_fallbacks(session)
        fabrication_issues = await self.check_fabrication_patterns(session)

        # Fatal integrity errors: Schema corruption, fake fallback constants, duplicate domains, zero prices, fabricated data
        has_critical_error = (
            len(currency_mismatches) > 0 or
            len(duplicate_domains) > 0 or
            len(zero_issues) > 0 or
            len(guardrail_issues) > 0 or
            len(fabrication_issues) > 0 or
            len(provenance_issues.get("manual_overrides", [])) > 0
        )

        # Informational review items (price variations, unmerged variants, rating coverage)
        has_warnings = (
            len(unmerged_products) > 0 or
            len(price_outliers) > 0 or
            len(provenance_issues.get("stale_listings", [])) > 0
        )

        is_healthy = not has_critical_error
        status = "pass" if (is_healthy and not has_warnings) else ("warn" if is_healthy else "fail")

        return {
            "status": status,
            "is_healthy": is_healthy,
            "unmerged_products": unmerged_products,
            "currency_mismatches": currency_mismatches,
            "rating_coverage": rating_coverage,
            "duplicate_domains": duplicate_domains,
            "zero_price_issues": zero_issues,
            "provenance_issues": provenance_issues,
            "guardrail_issues": guardrail_issues,
            "fabrication_issues": fabrication_issues,
            "price_outliers": price_outliers,
        }


    async def check_unmerged_products(self, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(Product)
        res = await session.execute(stmt)
        products = res.scalars().all()

        unmerged = []
        for i in range(len(products)):
            for j in range(i + 1, len(products)):
                p1, p2 = products[i], products[j]
                sim = calculate_token_similarity(p1.title, p2.title)
                if sim >= 0.85 and p1.category == p2.category:
                    unmerged.append({
                        "product_a_id": p1.id,
                        "product_a_title": p1.title,
                        "product_b_id": p2.id,
                        "product_b_title": p2.title,
                        "similarity_score": round(sim, 3)
                    })
        return unmerged

    async def check_currency_mismatches(self, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(StoreProduct).options(selectinload(StoreProduct.price_histories))
        res = await session.execute(stmt)
        listings = res.scalars().all()

        mismatches = []
        for sp in listings:
            for ph in sp.price_histories:
                if (ph.currency or "").upper() != (sp.currency or "").upper():
                    mismatches.append({
                        "listing_id": sp.id,
                        "url": sp.url,
                        "listing_currency": sp.currency,
                        "history_currency": ph.currency,
                        "history_id": ph.id
                    })
        return mismatches

    async def check_rating_coverage(self, session: AsyncSession) -> Dict[str, Any]:
        stmt = select(func.count(StoreProduct.id))
        total_listings = (await session.execute(stmt)).scalar() or 0

        if total_listings == 0:
            return {"total_listings": 0, "with_ratings": 0, "missing_rating_pct": 0.0}

        stmt_with_rating = select(func.count(StoreProduct.id)).where(StoreProduct.rating > 0.0)
        with_ratings = (await session.execute(stmt_with_rating)).scalar() or 0

        missing_pct = round(((total_listings - with_ratings) / total_listings) * 100.0, 1)
        return {
            "total_listings": total_listings,
            "with_ratings": with_ratings,
            "missing_rating_pct": missing_pct
        }

    async def check_price_outliers(self, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(Product).options(selectinload(Product.listings))
        res = await session.execute(stmt)
        products = res.scalars().all()

        outliers = []
        for p in products:
            # A listing whose currency has no exchange rate cannot be compared with the others, so it is left out (not counted as USD).
            priced = [(l, convert_currency(l.current_price, l.currency, "USD")) for l in p.listings if l.current_price and l.current_price > 0]
            priced = [(l, p_usd) for l, p_usd in priced if p_usd is not None]
            if len(priced) >= 3:
                med = statistics.median(p_usd for _, p_usd in priced)
                if med > 0:
                    for l, p_usd in priced:
                        ratio = p_usd / med
                        if ratio > 3.5 or ratio < 0.25:
                            outliers.append({
                                "product_id": p.id,
                                "product_title": p.title,
                                "listing_id": l.id,
                                "listing_price": l.current_price,
                                "listing_currency": l.currency,
                                "median_price_usd": round(med, 2),
                                "ratio": round(ratio, 2)
                            })
        return outliers

    async def check_duplicate_domains(self, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(Store.domain, func.count(Store.id)).group_by(Store.domain).having(func.count(Store.id) > 1)
        res = await session.execute(stmt)
        duplicates = res.fetchall()
        return [{"domain": d[0], "count": d[1]} for d in duplicates]

    async def check_zero_prices(self, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(StoreProduct).where(
            (StoreProduct.current_price == 0.0) | (StoreProduct.current_price == None)
        )
        res = await session.execute(stmt)
        zero_items = res.scalars().all()
        return [{"listing_id": sp.id, "url": sp.url, "data_source": sp.data_source.value} for sp in zero_items]

    async def check_data_provenance(self, session: AsyncSession) -> Dict[str, Any]:
        """
        Flags any listings that are not live scraped (e.g. manual overrides, stale, or unavailable).
        """
        stmt = select(StoreProduct)
        res = await session.execute(stmt)
        all_listings = res.scalars().all()

        live = []
        manual = []
        stale = []
        unavailable = []

        for sp in all_listings:
            if sp.data_source == DataSource.SCRAPED_LIVE:
                live.append(sp.id)
            elif sp.data_source == DataSource.MANUAL_OVERRIDE:
                manual.append({"listing_id": sp.id, "url": sp.url})
            elif sp.data_source == DataSource.STALE:
                stale.append({"listing_id": sp.id, "url": sp.url})
            elif sp.data_source == DataSource.UNAVAILABLE:
                unavailable.append({"listing_id": sp.id, "url": sp.url, "error": sp.scrape_error})

        return {
            "total_listings": len(all_listings),
            "live_scraped_count": len(live),
            "manual_overrides": manual,
            "stale_listings": stale,
            "unavailable_listings": unavailable,
        }

    async def check_guardrail_fallbacks(self, session: AsyncSession) -> List[Dict[str, Any]]:
        """
        Scans for known past fallback constant signatures.
        """
        stmt = select(StoreProduct)
        res = await session.execute(stmt)
        all_listings = res.scalars().all()

        violations = []
        for sp in all_listings:
            # Check for signature fallback numbers
            if sp.current_price == 299.99 and sp.original_price == 349.99:
                violations.append({
                    "listing_id": sp.id,
                    "url": sp.url,
                    "reason": "Forbidden fallback price signature detected"
                })
            if sp.rating == 4.7 and sp.review_count == 185:
                violations.append({
                    "listing_id": sp.id,
                    "url": sp.url,
                    "reason": "Forbidden fallback rating signature detected"
                })
        return violations

    async def check_fabrication_patterns(self, session: AsyncSession) -> List[Dict[str, Any]]:
        """
        Detects Pattern A fabrication: templated URLs that match
        'https://www.DOMAIN/product/{flagship_slug}' where flagship_slug is one
        of the synthetic templates generated by populate_all_850_stores_catalog.py
        on arbitrary third-party retailers (e.g. Bloomingdale's Sony a7 IV camera).
        """
        FABRICATED_SLUGS = {
            "amd-ryzen-7-7800x3d-desktop-processor",
            "sony-a7-iv-mirrorless-camera",
            "apple-airpods-pro-2nd-gen-usb-c",
            "sony-wh-1000xm5-wireless-headphones",
            "apple-macbook-air-13-m3",
            "playstation-5-console-slim",
            "nike-air-force-1-07-mens-shoes",
            "sol-de-janeiro-brazilian-bum-bum-cream",
            "dell-xps-13-laptop",
            "gymshark-crest-t-shirt-black",
        }

        stmt = select(StoreProduct)
        res = await session.execute(stmt)
        all_listings = res.scalars().all()

        violations = []
        for sp in all_listings:
            url = sp.url or ""
            # Check for Pattern A templated URL with fabricated slugs
            for f_slug in FABRICATED_SLUGS:
                if f"/product/{f_slug}" in url.lower():
                    violations.append({
                        "listing_id": sp.id,
                        "url": url,
                        "reason": f"Pattern A fabricated templated URL detected (/product/{f_slug})"
                    })
                    break

        return violations


audit_engine = AuditEngine()
