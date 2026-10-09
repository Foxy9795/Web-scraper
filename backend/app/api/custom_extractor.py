"""
custom_extractor.py — API Router for Custom CSS/XPath/Regex Rule-Based Scraping.
Allows users to monitor arbitrary websites by configuring visual/DOM selectors.
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone
import urllib.parse

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.services.custom_rule_extractor import execute_custom_rules_on_html, test_live_custom_rule
from app.services.matching import resolve_or_create_product
from app.models.store_product import StoreProduct
from app.models.store import Store
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode
from app.models.user import User
from sqlalchemy import select

router = APIRouter(prefix="/scraper/custom-rule", tags=["Custom Rule Scraper"])


class CustomRuleTestRequest(BaseModel):
    url: str = Field(..., max_length=2048, description="Target webpage URL")
    title_selector: Optional[str] = Field(None, max_length=500, description="CSS selector or XPath for title")
    price_selector: str = Field(..., max_length=500, description="CSS selector or XPath for current price")
    original_price_selector: Optional[str] = Field(None, max_length=500, description="CSS selector or XPath for original price (MRP)")
    in_stock_selector: Optional[str] = Field(None, max_length=500, description="CSS selector or XPath for in-stock indicator")
    image_selector: Optional[str] = Field(None, max_length=500, description="CSS selector or XPath for image")
    price_regex: Optional[str] = Field(None, max_length=200, description="Optional regex pattern to extract price digits")


class CustomRuleTrackRequest(CustomRuleTestRequest):
    category: Optional[str] = Field("Electronics", description="Product category")
    brand: Optional[str] = Field(None, description="Product brand")


@router.post("/test")
@limiter.limit("20/minute")
async def test_custom_rules(request: Request, req: CustomRuleTestRequest, _user: User = Depends(get_current_user)):
    """
    Tests custom extraction rules against a live URL without committing data to the catalog.
    """
    rules = {
        "title_selector": req.title_selector,
        "price_selector": req.price_selector,
        "original_price_selector": req.original_price_selector,
        "in_stock_selector": req.in_stock_selector,
        "image_selector": req.image_selector,
        "price_regex": req.price_regex,
    }
    result = await test_live_custom_rule(req.url, rules)
    return result


@router.post("/track")
@limiter.limit("20/minute")
async def track_product_with_custom_rules(
    request: Request,
    req: CustomRuleTrackRequest,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Scrapes a product using custom CSS/XPath rules and ingests it into the tracked catalog.
    """
    rules = {
        "title_selector": req.title_selector,
        "price_selector": req.price_selector,
        "original_price_selector": req.original_price_selector,
        "in_stock_selector": req.in_stock_selector,
        "image_selector": req.image_selector,
        "price_regex": req.price_regex,
    }
    result = await test_live_custom_rule(req.url, rules)
    if not result.get("ok"):
        raise HTTPException(
            status_code=400,
            detail=result.get("error", "Failed to extract required product title and price with the specified rules.")
        )

    data = result["data"]
    title = data["title"]
    price = data["price"]
    orig_price = data.get("original_price")
    currency = data.get("currency", "USD")
    image_url = data.get("image_url")
    in_stock = data.get("in_stock", True)

    parsed_url = urllib.parse.urlparse(req.url)
    domain = parsed_url.netloc.lower().removeprefix("www.")

    # 1. Resolve or create Store
    stmt_store = select(Store).where(Store.domain == domain)
    res_store = await db.execute(stmt_store)
    store = res_store.scalar_one_or_none()
    if not store:
        store = Store(
            name=domain.split(".")[0].capitalize(),
            domain=domain,
            slug=domain.replace(".", "-"),
            country=CountryCode.US,
            tier=StoreTier.TIER_B,
            status=StoreStatus.EXPERIMENTAL,
            verified_product_count=0
        )
        db.add(store)
        await db.flush()

    # 2. Resolve or create canonical Product
    product, _ = await resolve_or_create_product(
        db=db,
        scraped_title=title,
        category=req.category or "Electronics",
        brand=req.brand,
        image_url=image_url
    )

    # 3. Create StoreProduct listing
    stmt_sp = select(StoreProduct).where(
        StoreProduct.product_id == product.id,
        StoreProduct.store_id == store.id
    )
    res_sp = await db.execute(stmt_sp)
    store_product = res_sp.scalar_one_or_none()

    if not store_product:
        store_product = StoreProduct(
            product_id=product.id,
            store_id=store.id,
            url=req.url,
            current_price=price,
            original_price=orig_price,
            currency=currency,
            in_stock=in_stock,
            data_source=DataSource.SCRAPED_LIVE,
            scrape_layer_used="custom_rule_extractor",
            last_scraped_at=datetime.now(timezone.utc)
        )
        db.add(store_product)
        await db.flush()
    else:
        store_product.current_price = price
        store_product.original_price = orig_price
        store_product.in_stock = in_stock
        store_product.last_scraped_at = datetime.now(timezone.utc)

    # 4. Insert PriceHistory
    history = PriceHistory(
        store_product_id=store_product.id,
        price=price,
        currency=currency,
        data_source=DataSource.SCRAPED_LIVE,
        scrape_layer="custom_rule_extractor",
        recorded_at=datetime.now(timezone.utc)
    )
    db.add(history)
    await db.commit()

    return {
        "status": "success",
        "product_id": product.id,
        "product_title": product.title,
        "store_name": store.name,
        "price": price,
        "currency": currency,
        "image_url": image_url,
        "in_stock": in_stock
    }
