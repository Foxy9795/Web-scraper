from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.datetime_utils import format_utc_iso
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.review import Review
from app.models.user import User
from app.scraper.cascade import ScraperCascade
from app.scraper.reviews.review_scraper import extract_reviews_from_html
import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reviews", tags=["Reviews"])


@router.get("/product/{product_id}")
@limiter.limit("60/minute")
async def get_product_reviews(request: Request, product_id: int, db: AsyncSession = Depends(get_db)):
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.reviews),
        selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Product.id == product_id)

    res = await db.execute(stmt)
    product = res.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    all_reviews = []
    for listing in product.listings:
        store_name = listing.store.name if listing.store else "Store"
        for r in listing.reviews:
            all_reviews.append({
                "id": r.id,
                "store_product_id": r.store_product_id,
                "store_name": store_name,
                "author": r.author,
                "rating": r.rating,
                "title": r.title,
                "body": r.body,
                "verified_purchase": r.verified_purchase,
                "review_date": r.review_date,
                "scraped_at": format_utc_iso(r.scraped_at)
            })

    return {
        "product_id": product.id,
        "product_title": product.title,
        "reviews": all_reviews,
        "total_reviews": len(all_reviews)
    }


@router.post("/product/{product_id}/scrape")
@limiter.limit("20/minute")
async def trigger_review_scrape(request: Request, product_id: int, _user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """
    Triggers live review extraction for a product's store listings and saves real Review rows to the database.
    """
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Product.id == product_id)

    res = await db.execute(stmt)
    product = res.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    cascade = ScraperCascade()
    new_reviews_count = 0

    for listing in product.listings:
        try:
            html, _layer = await cascade.fetch_html(listing.url)

            if html:
                # Re-running the scrape must not duplicate reviews that are already stored.
                existing = {
                    (r.author or "", (r.body or "")[:200])
                    for r in (await db.execute(select(Review).where(Review.store_product_id == listing.id))).scalars().all()
                }
                extracted = extract_reviews_from_html(html, domain=listing.store.domain if listing.store else "")
                for r_data in extracted:
                    if (r_data["author"] or "", (r_data["body"] or "")[:200]) in existing:
                        continue
                    existing.add((r_data["author"] or "", (r_data["body"] or "")[:200]))
                    rev = Review(
                        store_product_id=listing.id,
                        author=r_data["author"],
                        rating=r_data["rating"],
                        title=r_data.get("title"),
                        body=r_data["body"],
                        verified_purchase=r_data.get("verified_purchase", True),
                        review_date=r_data.get("review_date")
                    )
                    db.add(rev)
                    new_reviews_count += 1
        except Exception:
            logger.debug("reviews.trigger_review_scrape: ignored error", exc_info=True)

    await db.commit()

    return {
        "status": "success",
        "product_id": product.id,
        "new_reviews_scraped": new_reviews_count
    }
