"""
export.py — CSV & JSON Export API Endpoints for PriceHound Gen 5.

Provides endpoints to download:
  - Product Catalog in CSV format
  - Product 90-Day Price History in CSV format
  - Full Database JSON Backup Dump
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.api.auth import get_current_user
from app.models.user import User
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.core.rate_limit import limiter
from app.services.exporter import (
    generate_products_csv,
    generate_history_csv,
    generate_deals_csv,
    generate_full_backup_json
)

router = APIRouter(prefix="/export", tags=["Data Export & Reporting"])


@router.get("/products/csv")
@router.get("/catalog.csv")
@limiter.limit("15/minute")
async def export_all_products_csv(
    request: Request,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Download entire product catalog as a CSV spreadsheet."""
    stmt = select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store))
    products = (await db.execute(stmt)).scalars().all()

    catalog_data = []
    for p in products:
        listing = p.listings[0] if p.listings else None
        store_name = listing.store.name if listing and listing.store else "Store"
        price = listing.current_price if listing else None
        mrp = listing.original_price if listing else None
        discount_pct = round(((mrp - price) / mrp) * 100, 1) if (mrp and price and mrp > price) else 0.0
        currency = listing.currency if listing else "USD"
        url = listing.url if listing else ""
        ds_val = listing.data_source.value if (listing and hasattr(listing.data_source, "value")) else ("scraped_live" if listing else "unavailable")

        catalog_data.append({
            "id": p.id,
            "title": p.title,
            "store_name": store_name,
            "price": price,
            "mrp": mrp,
            "discount_pct": discount_pct,
            "currency": currency,
            "status": "ACTIVE",
            "url": url,
            "image_url": p.image_url,
            "data_source": ds_val,
            "scrape_layer_used": listing.scrape_layer_used if listing else "",
            "winning_selector": listing.winning_selector if listing else "",
            "last_scraped_at": listing.last_scraped_at.isoformat() if (listing and listing.last_scraped_at) else "",
            "updated_at": p.updated_at.isoformat() if p.updated_at else ""
        })

    csv_content = generate_products_csv(catalog_data)

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pricehound_catalog.csv"}
    )


@router.get("/products/{product_id}/history/csv")
@limiter.limit("15/minute")
async def export_product_history_csv(
    product_id: int,
    request: Request,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Download 90-day price history for a specific product as a CSV spreadsheet."""
    product = await db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    stmt = (select(PriceHistory, Store.name).join(StoreProduct, PriceHistory.store_product_id == StoreProduct.id).join(Store, StoreProduct.store_id == Store.id)
            .where(StoreProduct.product_id == product_id).order_by(PriceHistory.recorded_at.asc(), PriceHistory.id.asc()))
    history_entries = (await db.execute(stmt)).all()

    history_data = [
        {
            "timestamp": h.recorded_at,
            "price": h.price,
            "currency": h.currency,
            "data_source": h.data_source.value if hasattr(h.data_source, "value") else str(h.data_source),
            "scrape_layer": h.scrape_layer or "",
            "store": store_name,
        }
        for h, store_name in history_entries
    ]

    csv_content = generate_history_csv(
        product_title=product.title,
        history_entries=history_data,
        currency="USD"
    )

    clean_slug = product.canonical_slug[:30] if product.canonical_slug else f"product_{product_id}"
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=price_history_{clean_slug}.csv"}
    )


@router.get("/deals/csv")
@limiter.limit("15/minute")
async def export_deals_csv(
    request: Request,
    category: Optional[str] = Query(None, description="Filter deals by category"),
    currency: str = Query("USD", description="Target currency"),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Download the current deals feed as a CSV spreadsheet."""
    from app.api.deals import compute_best_deals
    data = await compute_best_deals(db, category, currency.upper().strip() or "USD", 50)
    return Response(
        content=generate_deals_csv(data["deals"]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pricehound_deals.csv"},
    )


@router.get("/backup/json")
@limiter.limit("10/minute")
async def export_full_backup_json(
    request: Request,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Download full JSON database dump."""
    prod_stmt = select(Product).options(selectinload(Product.listings))
    products = (await db.execute(prod_stmt)).scalars().all()

    store_stmt = select(Store)
    stores = (await db.execute(store_stmt)).scalars().all()

    prod_data = []
    for p in products:
        listing = p.listings[0] if p.listings else None
        prod_data.append({
            "id": p.id,
            "title": p.title,
            "canonical_slug": p.canonical_slug,
            "brand": p.brand,
            "category": p.category,
            "price": listing.current_price if listing else None,
            "mrp": listing.original_price if listing else None,
            "currency": listing.currency if listing else "USD",
            "url": listing.url if listing else "",
            "image_url": p.image_url,
            "provenance": listing.data_source.value if listing and hasattr(listing.data_source, "value") else "scraped_live",
        })

    store_data = [
        {
            "id": s.id,
            "name": s.name,
            "domain": s.domain,
            "country": s.country.value if hasattr(s.country, "value") else str(s.country),
            "tier": s.tier.value if hasattr(s.tier, "value") else str(s.tier)
        }
        for s in stores
    ]

    backup = generate_full_backup_json(products=prod_data, stores=store_data)
    return backup
