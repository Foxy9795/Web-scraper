"""
Unit tests for Google AI Studio (Gemini) integration endpoints.
Follows AGENTS.md Rule 5: uses injected client fixture from conftest.py.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ai_status_endpoint(client: AsyncClient):
    """Verify /api/v1/ai/status returns available features."""
    resp = await client.get("/api/v1/ai/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert "features" in data
    assert "autonomous_deal_reasoning" in data["features"]


@pytest.mark.asyncio
async def test_ai_analyze_deal_heuristic_fallback(client: AsyncClient):
    """Verify /api/v1/ai/analyze-deal operates reliably with fallback heuristics when unconfigured."""
    payload = {
        "title": "Sony WH-1000XM5 Wireless Headphones",
        "current_price": 279.99,
        "original_price": 399.99,
        "lowest_price": 279.99,
        "highest_price": 399.99,
        "store_count": 5,
        "currency": "USD",
        "rating": 4.6,
        "review_count": 8420
    }
    resp = await client.post("/api/v1/ai/analyze-deal", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "recommendation" in data
    assert data["recommendation"] in ["BUY NOW", "WAIT", "NEUTRAL", "DON'T BUY"]
    assert "confidence_score" in data
    assert "key_takeaways" in data
    assert len(data["key_takeaways"]) > 0


@pytest.mark.asyncio
async def test_ai_smart_search_fallback(client: AsyncClient):
    """Verify /api/v1/ai/smart-search endpoint returns query structure."""
    payload = {"query": "cheap gaming laptop under 800 with 16GB RAM"}
    resp = await client.post("/api/v1/ai/smart-search", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "keywords" in data or "cleaned_keywords" in data
