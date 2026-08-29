from typing import Dict, Any, List
from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.store_listing import StoreListing
from app.models.product import Product
from app.models.alert import PriceAlert

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/resolution", response_model=Dict[str, Any])
async def get_resolution_stats(db: AsyncSession = Depends(get_db)):
    """
    Computes scraper layer distribution statistics (% of stores resolved per layer)
    and tracking activity metrics.
    """
    # 1. Store listings layer breakdown
    stmt_listings = select(StoreListing)
    listings = (await db.execute(stmt_listings)).scalars().all()
    total_listings = len(listings)

    layer_counts = Counter(l.resolution_layer for l in listings)
    layer_breakdown = {}
    for layer, count in layer_counts.items():
        pct = round((count / total_listings) * 100, 1) if total_listings > 0 else 0.0
        layer_breakdown[layer] = {
            "count": count,
            "percentage": pct
        }

    # 2. Total Products and Alerts
    total_products = (await db.execute(select(func.count(Product.id)))).scalar() or 0
    active_alerts = (await db.execute(select(func.count(PriceAlert.id)).where(PriceAlert.active == True))).scalar() or 0

    # 3. Top Most Tracked / Multi-Store Products
    stmt_top = select(Product).options(selectinload(Product.listings)).order_by(Product.id.desc()).limit(5)
    top_prods = (await db.execute(stmt_top)).scalars().all()
    most_tracked = [
        {
            "id": p.id,
            "name": p.canonical_name,
            "category": p.category,
            "stores_count": len(p.listings),
            "best_price": min([l.price for l in p.listings]) if p.listings else 0.0
        }
        for p in top_prods
    ]

    return {
        "total_products": total_products,
        "total_store_listings": total_listings,
        "active_alerts_count": active_alerts,
        "layer_breakdown": layer_breakdown,
        "most_tracked": most_tracked
    }
