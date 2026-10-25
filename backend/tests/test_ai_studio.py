"""
Unit tests for Google AI Studio (Gemini) integration endpoints.
Follows AGENTS.md Rule 5: uses injected client fixture from conftest.py.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_analyze_deal_prompt_handles_missing_optional_fields(monkeypatch):
    """Regression: `{original_price:.2f} if original_price else 'N/A'` was a literal inside the f-string,
    so omitted optional prices raised TypeError and provided ones printed the words 'if original_price' to the model."""
    from app.services.ai_studio import GoogleAIStudioService

    from app.core.config import settings
    monkeypatch.setattr(settings, "ENABLE_GEMINI", True)   # Gemini is opt-in: these tests simulate an owner who enabled it
    service = GoogleAIStudioService()
    service.api_key = "test-key-not-real"
    seen = {}

    async def fake_generate(prompt, temperature=0.2, timeout=12.0):
        seen["prompt"] = prompt
        return '{"recommendation": "buy now", "confidence_score": 250, "verdict": "ok", "key_takeaways": ["a"]}', "fake-model"

    monkeypatch.setattr(service, "_generate_content", fake_generate)

    result = await service.analyze_deal(title="Widget", current_price=10.0, history_points=6, history_days=30.0)  # every optional price omitted
    assert "N/A" in seen["prompt"] and "if original_price" not in seen["prompt"]
    assert result["recommendation"] == "BUY NOW"          # normalised
    assert result["confidence_score"] == 100              # clamped from 250

    seen.clear()
    await service.analyze_deal(title="Widget", current_price=10.0, original_price=20.0, lowest_price=9.5, rating=4.5, review_count=12, history_points=6, history_days=30.0)
    assert "USD 20.00" in seen["prompt"] and "USD 9.50" in seen["prompt"] and "4.5 (12 reviews)" in seen["prompt"]
    assert "if original_price" not in seen["prompt"] and "if lowest_price" not in seen["prompt"]


def test_model_output_is_whitelisted_and_bounded():
    from app.services.ai_studio import _sanitize_analysis

    cleaned = _sanitize_analysis({
        "recommendation": "SELL EVERYTHING",
        "verdict": "x" * 5000,
        "confidence_score": "not a number",
        "key_takeaways": ["t"] * 50,
        "optimal_target_price": -3,
        "injected_field": "<script>alert(1)</script>",
    })
    assert cleaned["recommendation"] == "NEUTRAL"
    assert len(cleaned["verdict"]) == 800 and cleaned["confidence_score"] == 60
    assert len(cleaned["key_takeaways"]) == 6 and cleaned["optimal_target_price"] is None
    assert "injected_field" not in cleaned
    with pytest.raises(ValueError):
        _sanitize_analysis(["not", "an", "object"])


@pytest.mark.asyncio
async def test_gemini_api_key_travels_in_a_header_not_the_url(monkeypatch):
    """httpx logs request URLs at INFO, so a `?key=` query string would leak the secret into the log."""
    import httpx
    from app.services.ai_studio import GoogleAIStudioService

    from app.core.config import settings
    monkeypatch.setattr(settings, "ENABLE_GEMINI", True)   # Gemini is opt-in: simulate an owner who enabled it
    service = GoogleAIStudioService()
    service.api_key = "SECRET-KEY-VALUE-123"
    captured = {}

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        captured["url"], captured["headers"] = url, headers
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    text, _model = await service._generate_content("hello")
    assert text == "{}"
    assert "SECRET-KEY-VALUE-123" not in captured["url"] and "key=" not in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == "SECRET-KEY-VALUE-123"
