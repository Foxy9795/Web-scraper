"""
PriceHound Gen 6 — Google AI Studio (Gemini) API Endpoints.
Provides AI-powered deal reasoning, markdown authenticity analysis, and natural-language search parsing.
"""

from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.auth import get_current_user
from app.services.ai_studio import google_ai_studio

# Every route proxies a paid third-party model call, so callers must be authenticated.
router = APIRouter(prefix="/ai", tags=["AI Studio Intelligence"], dependencies=[Depends(get_current_user)])


class DealAnalysisRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=300)
    current_price: float = Field(..., gt=0)
    original_price: Optional[float] = None
    lowest_price: Optional[float] = None
    highest_price: Optional[float] = None
    store_count: int = Field(default=1, ge=1)
    currency: str = Field(default="USD")
    rating: Optional[float] = None
    review_count: Optional[int] = None


class SmartSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)


@router.get("/status")
async def get_ai_status():
    """Returns whether Google AI Studio integration is configured."""
    return {
        "status": "ready" if google_ai_studio.is_configured() else "unconfigured",
        "model": google_ai_studio.model,
        "features": [
            "autonomous_deal_reasoning",
            "fake_markdown_detection",
            "natural_language_search_parsing",
            "spec_extraction"
        ]
    }


@router.post("/analyze-deal")
async def analyze_product_deal(payload: DealAnalysisRequest):
    """
    Submits product pricing metrics to Google AI Studio for deep buying advice,
    confidence scoring, and discount authenticity verification.
    """
    result = await google_ai_studio.analyze_deal(
        title=payload.title,
        current_price=payload.current_price,
        original_price=payload.original_price,
        lowest_price=payload.lowest_price,
        highest_price=payload.highest_price,
        store_count=payload.store_count,
        currency=payload.currency,
        rating=payload.rating,
        review_count=payload.review_count,
    )
    return result


@router.post("/smart-search")
async def parse_smart_search(payload: SmartSearchRequest):
    """
    Parses conversational queries (e.g. '4K 144Hz monitor under $300')
    into structured search attributes using Google AI Studio.
    """
    return await google_ai_studio.parse_smart_search(payload.query)
