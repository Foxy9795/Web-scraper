"""The deal check can use a small language model running on this computer (Ollama): same grounding rules as Gemini, nothing sent out, a clear message when it is not running."""
import json

import pytest

from app.core.config import settings
from app.services.ai_studio import GoogleAIStudioService

FACTS = dict(title="Test Gadget 9000", current_price=80.0, original_price=100.0, lowest_price=78.0, highest_price=105.0, store_count=2, currency="USD",
             history_points=9, history_days=30.0)


def _service(monkeypatch, answer=None, reason="local-unreachable"):
    monkeypatch.setattr(settings, "ENABLE_LOCAL_SLM", True)
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen2.5:3b")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    svc = GoogleAIStudioService()
    svc.cache.get = lambda key: None
    svc.cache.put = lambda key, value: None

    async def fake(prompt, **kwargs):
        return (answer, "ollama:qwen2.5:3b") if answer is not None else (None, reason)

    svc._generate_local = fake
    return svc


@pytest.mark.asyncio
async def test_a_grounded_local_answer_is_used(monkeypatch):
    answer = json.dumps({"recommendation": "BUY NOW", "verdict": "At USD 80.00 it is 20% below the list price of USD 100.00.", "confidence_score": 70,
                         "is_fake_discount": False, "fake_discount_explanation": "", "optimal_target_price": None, "key_takeaways": ["Lowest recorded: 78.00"]})
    result = await _service(monkeypatch, answer).analyze_deal(use_ai=True, **FACTS)
    assert result["ai_used"] is True and result["model_used"] == "ollama:qwen2.5:3b" and result["recommendation"] == "BUY NOW"


@pytest.mark.asyncio
async def test_a_local_answer_with_an_invented_figure_is_discarded(monkeypatch):
    answer = json.dumps({"recommendation": "BUY NOW", "verdict": "Down from USD 349.00 last week.", "confidence_score": 90, "is_fake_discount": False,
                         "fake_discount_explanation": "", "optimal_target_price": None, "key_takeaways": []})
    result = await _service(monkeypatch, answer).analyze_deal(use_ai=True, **FACTS)
    assert result["ai_used"] is False and result["ai_rejected"] is True and "discarded" in result["verdict"]


@pytest.mark.asyncio
async def test_thin_history_still_caps_a_local_answer_at_neutral(monkeypatch):
    answer = json.dumps({"recommendation": "BUY NOW", "verdict": "A good price.", "confidence_score": 95, "is_fake_discount": True,
                         "fake_discount_explanation": "inflated", "optimal_target_price": None, "key_takeaways": []})
    thin = {**FACTS, "history_points": 1, "history_days": 0.0}
    result = await _service(monkeypatch, answer).analyze_deal(use_ai=True, **thin)
    assert result["recommendation"] == "NEUTRAL" and result["is_fake_discount"] is False and result["confidence_score"] <= 40


@pytest.mark.asyncio
async def test_when_ollama_is_not_running_the_built_in_rules_answer_and_say_how_to_start_it(monkeypatch):
    result = await _service(monkeypatch, None, "local-unreachable").analyze_deal(use_ai=True, **FACTS)
    assert result["ai_used"] is False and "Ollama is not running" in result["verdict"]
