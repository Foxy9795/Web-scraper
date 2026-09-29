import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user, get_optional_current_user
from app.models.user import User
from app.models.product_group import ProductGroup, ProductGroupItem
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.bundle_optimizer import compute_bundle_pricing, generate_smart_group_suggestions

logger = logging.getLogger("pricehound.api.groups")
router = APIRouter(prefix="/groups", tags=["Product Groups & Bundles"])


# ── SCHEMAS ──────────────────────────────────────────────────────────────────

class GroupCreateSchema(BaseModel):
    name: str
    description: Optional[str] = None
    icon: Optional[str] = "📦"
    color: Optional[str] = "#10b981"
    target_budget: Optional[float] = None
    is_smart: Optional[bool] = False
    smart_filter: Optional[str] = None
    product_ids: Optional[List[int]] = None


class GroupUpdateSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    target_budget: Optional[float] = None


class GroupItemAddSchema(BaseModel):
    product_id: int
    quantity: Optional[int] = 1
    notes: Optional[str] = None


# ── ROUTES ───────────────────────────────────────────────────────────────────

@router.get("/")
@limiter.limit("60/minute")
async def list_groups(
    request: Request,
    currency: str = Query("USD", description="Target display currency"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists all product groups and project bundles belonging to the authenticated user.
    """
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.user_id == current_user.id).order_by(ProductGroup.created_at.desc())

    groups = (await db.execute(stmt)).scalars().all()

    results = []
    for g in groups:
        pricing = compute_bundle_pricing(g, currency)
        results.append({
            "id": g.id,
            "name": g.name,
            "slug": g.slug,
            "description": g.description,
            "icon": g.icon,
            "color": g.color,
            "target_budget": g.target_budget,
            "is_smart": g.is_smart,
            "item_count": pricing["item_count"],
            "best_split_total": pricing["best_split_total"],
            "total_msrp": pricing["total_msrp"],
            "total_savings": pricing["total_savings"],
            "total_savings_percent": pricing["total_savings_percent"],
            "budget_analysis": pricing["budget_analysis"],
            "currency": currency,
            "preview_items": [
                {
                    "product_id": it["product_id"],
                    "title": it["title"],
                    "image_url": it["image_url"],
                    "unit_price": it["unit_price"]
                }
                for it in pricing["items"][:4]
            ],
            "created_at": g.created_at.isoformat() if g.created_at else None,
        })

    return {
        "groups": results,
        "count": len(results),
        "currency": currency
    }


@router.get("/suggestions")
@limiter.limit("60/minute")
async def get_smart_group_suggestions(
    request: Request,
    _current_user: Optional[User] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Recommends smart grouping clusters (by category, brand, or ecosystem synergy).
    """
    stmt = select(Product).options(
        selectinload(Product.listings)
    )
    products = (await db.execute(stmt)).scalars().all()

    suggestions = generate_smart_group_suggestions(products)
    return {
        "suggestions": suggestions,
        "count": len(suggestions)
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def create_group(
    request: Request,
    payload: GroupCreateSchema,
    currency: str = Query("USD"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Creates a new product group or project bundle owned by the authenticated user.
    """
    if not payload.name or not payload.name.strip():
        raise HTTPException(status_code=400, detail="Group name is required.")

    group = ProductGroup(
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        icon=payload.icon or "📦",
        color=payload.color or "#10b981",
        target_budget=payload.target_budget,
        is_smart=payload.is_smart or False,
        smart_filter=payload.smart_filter,
        user_id=current_user.id
    )
    db.add(group)
    await db.commit()
    await db.refresh(group)

    # Attach initial products if provided
    if payload.product_ids:
        for pid in payload.product_ids:
            # Verify product exists
            p_stmt = select(Product).where(Product.id == pid)
            prod = (await db.execute(p_stmt)).scalar_one_or_none()
            if prod:
                item = ProductGroupItem(
                    group_id=group.id,
                    product_id=prod.id,
                    quantity=1
                )
                db.add(item)
        await db.commit()

    # Re-fetch with relationships
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.id == group.id, ProductGroup.user_id == current_user.id)
    refreshed = (await db.execute(stmt)).scalar_one()

    return compute_bundle_pricing(refreshed, currency)


@router.get("/{group_id}")
@limiter.limit("60/minute")
async def get_group_detail(
    request: Request,
    group_id: int,
    currency: str = Query("USD", description="Target display currency"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieves deep bundle pricing matrix, basket optimization, and budget delta.
    """
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)

    group = (await db.execute(stmt)).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Product group not found.")

    return compute_bundle_pricing(group, currency)


@router.patch("/{group_id}")
@limiter.limit("30/minute")
async def update_group(
    request: Request,
    group_id: int,
    payload: GroupUpdateSchema,
    currency: str = Query("USD"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Updates group name, description, budget, icon, or accent color for an owned group.
    """
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)

    group = (await db.execute(stmt)).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Product group not found.")

    if payload.name is not None and payload.name.strip():
        group.name = payload.name.strip()
    if payload.description is not None:
        group.description = payload.description.strip() if payload.description else None
    if payload.icon is not None:
        group.icon = payload.icon
    if payload.color is not None:
        group.color = payload.color
    if payload.target_budget is not None:
        group.target_budget = payload.target_budget if payload.target_budget > 0 else None

    await db.commit()
    await db.refresh(group)

    return compute_bundle_pricing(group, currency)


@router.delete("/{group_id}")
@limiter.limit("30/minute")
async def delete_group(
    request: Request,
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Permanently removes a product group belonging to the authenticated user.
    """
    stmt = select(ProductGroup).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)
    group = (await db.execute(stmt)).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Product group not found.")

    await db.delete(group)
    await db.commit()

    return {
        "status": "success",
        "message": f"Deleted group '{group.name}'",
        "group_id": group_id
    }


@router.post("/{group_id}/items")
@limiter.limit("30/minute")
async def add_item_to_group(
    request: Request,
    group_id: int,
    payload: GroupItemAddSchema,
    currency: str = Query("USD"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Adds a product into a user's owned group with specified quantity and notes.
    """
    # Verify group exists and belongs to current user
    g_stmt = select(ProductGroup).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)
    group = (await db.execute(g_stmt)).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Product group not found.")

    # Verify product exists
    p_stmt = select(Product).where(Product.id == payload.product_id)
    product = (await db.execute(p_stmt)).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    # Check if item already in group
    item_stmt = select(ProductGroupItem).where(
        ProductGroupItem.group_id == group_id,
        ProductGroupItem.product_id == payload.product_id
    )
    existing_item = (await db.execute(item_stmt)).scalar_one_or_none()

    if existing_item:
        existing_item.quantity = max(1, existing_item.quantity + (payload.quantity or 1))
        if payload.notes:
            existing_item.notes = payload.notes.strip()
    else:
        new_item = ProductGroupItem(
            group_id=group_id,
            product_id=payload.product_id,
            quantity=max(1, payload.quantity or 1),
            notes=payload.notes.strip() if payload.notes else None
        )
        db.add(new_item)

    await db.commit()

    # Re-fetch full group
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)
    refreshed = (await db.execute(stmt)).scalar_one()

    return compute_bundle_pricing(refreshed, currency)


@router.delete("/{group_id}/items/{product_id}")
@limiter.limit("30/minute")
async def remove_item_from_group(
    request: Request,
    group_id: int,
    product_id: int,
    currency: str = Query("USD"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Removes a product from an owned product group.
    """
    # Verify group ownership first
    g_stmt = select(ProductGroup).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)
    group = (await db.execute(g_stmt)).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=404, detail="Product group not found.")

    stmt = select(ProductGroupItem).where(
        ProductGroupItem.group_id == group_id,
        ProductGroupItem.product_id == product_id
    )
    item = (await db.execute(stmt)).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Product item not in this group.")

    await db.delete(item)
    await db.commit()

    # Re-fetch full group
    stmt = select(ProductGroup).options(
        selectinload(ProductGroup.items).selectinload(ProductGroupItem.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(ProductGroup.id == group_id, ProductGroup.user_id == current_user.id)
    refreshed = (await db.execute(stmt)).scalar_one_or_none()

    if not refreshed:
        raise HTTPException(status_code=404, detail="Product group not found.")

    return compute_bundle_pricing(refreshed, currency)

