"""Gemini is available but never automatic: it is called only on an explicit request, once per distinct question, within a daily budget."""
import asyncio
from types import SimpleNamespace

import pytest

from app.api.intelligence import _deal_facts
from app.core.config import settings
from app.services.ai_studio import GoogleAIStudioService
from app.services.gemini_budget import DailyBudget, ResultCache

FACTS = dict(title="Widget", current_price=80.0, original_price=100.0, lowest_price=78.0, highest_price=100.0, store_count=2, currency="USD", history_points=6, history_days=30.0)


def _service(monkeypatch, tmp_path, limit=5):
    monkeypatch.setattr(settings, "ENABLE_GEMINI", True)
    monkeypatch.setattr(settings, "GEMINI_DAILY_CALL_LIMIT", limit)
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    service = GoogleAIStudioService()
    service.api_key = "AIza-this-is-a-fake-test-key"
    return service


def test_defaults_use_a_cheap_model_and_a_daily_cap():
    assert "flash-lite" in settings.model_fields["GEMINI_MODEL"].default
    assert 0 < settings.model_fields["GEMINI_DAILY_CALL_LIMIT"].default <= 100
    assert settings.model_fields["ENABLE_GEMINI"].default is True   # not disabled: usable as soon as a key is present


def test_disabled_or_keyless_is_not_configured(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)
    assert service.is_configured() is True
    service.api_key = ""
    assert service.is_configured() is False
    service.api_key = "AIza-this-is-a-fake-test-key"
    monkeypatch.setattr(settings, "ENABLE_GEMINI", False)
    assert service.is_configured() is False


def test_viewing_a_page_never_calls_gemini(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)

    async def boom(*a, **k):
        raise AssertionError("Gemini was called while merely viewing a product")

    monkeypatch.setattr(service, "_generate_content", boom)
    result = service.cached_or_heuristic(**FACTS)          # what the suite endpoint does
    assert result["ai_used"] is False and result["model_used"] == "built-in rules" and result["ai_available"] is True


def test_one_call_per_question_then_cache(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)
    calls = []

    async def fake(prompt, temperature=0.2, timeout=12.0):
        calls.append(prompt)
        return '{"recommendation": "WAIT", "confidence_score": 70, "verdict": "ok", "key_takeaways": ["a"]}', "gemini-2.5-flash-lite"

    monkeypatch.setattr(service, "_generate_content", fake)
    first = asyncio.run(service.analyze_deal(**FACTS))
    second = asyncio.run(service.analyze_deal(**FACTS))
    assert len(calls) == 1 and first["ai_used"] is True and second["from_cache"] is True
    assert service.cached_or_heuristic(**FACTS)["from_cache"] is True      # the product page now shows the answer without calling again
    asyncio.run(service.analyze_deal(**{**FACTS, "current_price": 70.0}))   # a different question is a new call
    assert len(calls) == 2


def test_daily_budget_stops_calls_and_survives_restart(tmp_path):
    path = tmp_path / "budget.json"
    first = DailyBudget(lambda: str(path), lambda: 2)
    assert first.try_spend() and first.try_spend() and not first.try_spend()
    assert DailyBudget(lambda: str(path), lambda: 2).remaining() == 0     # a new process still sees today's spending


def test_exhausted_budget_makes_no_network_call(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path, limit=0)
    posted = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **k):
            posted.append(a)
            raise AssertionError("posted although the budget is spent")

    monkeypatch.setattr("app.services.ai_studio.httpx.AsyncClient", FakeClient)
    raw, why = asyncio.run(service._generate_content("hello"))
    assert raw is None and why == "budget-exhausted" and not posted


def test_thin_history_makes_no_claims(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)
    result = service.heuristic_deal(**{**FACTS, "history_points": 1, "original_price": 400.0, "highest_price": 80.0})
    assert result["recommendation"] == "NEUTRAL" and result["is_fake_discount"] is False
    assert "not enough history" in result["verdict"]


def test_readings_from_one_evening_make_no_claims(monkeypatch, tmp_path):
    """Regression: three readings taken within hours flagged 'artificial markup' and 'BUY NOW 85%' against a store."""
    service = _service(monkeypatch, tmp_path)
    result = service.heuristic_deal(**{**FACTS, "history_points": 3, "history_days": 0.2, "original_price": 82.37, "current_price": 45.37, "highest_price": 45.37})
    assert result["recommendation"] == "NEUTRAL" and result["is_fake_discount"] is False
    week = service.heuristic_deal(**{**FACTS, "history_points": 3, "history_days": 8.0})
    assert week["recommendation"] in ("BUY NOW", "WAIT")


def test_list_price_is_converted_to_the_display_currency():
    """Regression: an INR list price (349) was compared with a converted USD price (2.06) and read as a 99% drop."""
    listing = SimpleNamespace(current_price=179.0, original_price=349.0, currency="INR", price_histories=[])
    facts = _deal_facts(SimpleNamespace(title="Cable", listings=[listing]), "USD")
    assert 0 < facts["original_price"] < 10 and facts["original_price"] > facts["current_price"]
    assert round(facts["original_price"] / facts["current_price"], 2) == round(349 / 179, 2)


def test_result_cache_expires():
    cache = ResultCache(lambda: 0)   # ttl 0: nothing is ever fresh
    cache.put("k", 1)
    assert cache.get("k") is None


THIN = dict(title="W", current_price=45.37, original_price=82.37, lowest_price=45.37, highest_price=45.37, store_count=1, currency="USD", history_points=3, history_days=0.2)


def test_invented_figures_are_rejected():
    """Regression: Gemini cited a $108.83 list price and a $59.95 90-day high that were nowhere in the data."""
    from app.services.ai_studio import ground_ai_result
    bad = {"verdict": "The list price of $108.83 exceeds the 90-day high of $59.95.", "key_takeaways": [], "recommendation": "WAIT", "confidence_score": 95, "is_fake_discount": True}
    assert ground_ai_result(dict(bad), THIN) is None


def test_figures_from_the_data_pass_and_thin_history_caps_the_call():
    from app.services.ai_studio import ground_ai_result
    ok = {"verdict": "Priced 44.9% below the list price of $82.37; too little history to judge.", "key_takeaways": ["Current price: USD 45.37"],
          "recommendation": "BUY NOW", "confidence_score": 90, "is_fake_discount": True, "fake_discount_explanation": "x"}
    result = ground_ai_result(dict(ok), THIN)
    assert result["recommendation"] == "NEUTRAL" and result["is_fake_discount"] is False and result["confidence_score"] <= 40


def test_an_ungrounded_answer_falls_back_to_the_built_in_rules(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)

    async def invented(prompt, temperature=0.2, timeout=12.0):
        return '{"recommendation": "WAIT", "confidence_score": 95, "verdict": "List price $108.83 vs high $59.95.", "key_takeaways": ["a"]}', "m"

    monkeypatch.setattr(service, "_generate_content", invented)
    result = asyncio.run(service.analyze_deal(**FACTS))
    assert result["ai_used"] is False and result["ai_rejected"] is True and "discarded" in result["verdict"]
    assert service.cached_or_heuristic(**FACTS).get("from_cache") is None     # a rejected answer is never cached


def test_a_404_model_is_remembered_and_costs_no_budget(monkeypatch, tmp_path):
    import httpx
    service = _service(monkeypatch, tmp_path, limit=5)
    seen = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None, **k):
            model = url.split("/models/")[1].split(":")[0]
            seen.append(model)
            if model == service.model:
                return httpx.Response(404, json={"error": "not found"})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    monkeypatch.setattr("app.services.ai_studio.httpx.AsyncClient", FakeClient)
    asyncio.run(service._generate_content("hello"))
    assert service.budget.used() == 1                      # the 404 attempt was refunded; only the fallback counted
    asyncio.run(service._generate_content("hello again"))
    assert seen.count(service.model) == 1                  # the dead model was not tried a second time


def test_default_model_is_a_lite_model_that_exists():
    assert settings.model_fields["GEMINI_MODEL"].default == "gemini-3.1-flash-lite"


def test_numbers_printed_in_the_prompt_may_be_repeated():
    """Regression: 'the 90-day high' was rejected because 90 is in the prompt's wording, not in the price facts."""
    from app.services.ai_studio import ground_ai_result
    answer = {"verdict": "The price of USD 45.37 is below the 90-day high of USD 59.95.", "key_takeaways": [], "recommendation": "WAIT", "confidence_score": 50, "is_fake_discount": False}
    facts = {**THIN, "highest_price": 59.95}
    assert ground_ai_result(dict(answer), facts) is None                                   # 90 alone is not a fact
    assert ground_ai_result(dict(answer), facts, "90-Day Historical Highest: USD 59.95") is not None


def test_buy_now_needs_a_real_reason_and_the_verdict_names_it(monkeypatch, tmp_path):
    service = _service(monkeypatch, tmp_path)
    flat = service.heuristic_deal(**{**FACTS, "current_price": 100.0, "original_price": 100.0, "lowest_price": 99.0})
    assert flat["recommendation"] == "WAIT" and "no clear buy signal" in flat["verdict"] and "0.0% below" not in flat["verdict"]
    low = service.heuristic_deal(**{**FACTS, "current_price": 78.0, "original_price": 100.0, "lowest_price": 78.0})
    assert low["recommendation"] == "BUY NOW" and "lowest price recorded" in low["verdict"]
    near = service.heuristic_deal(**{**FACTS, "current_price": 79.0, "original_price": 80.0, "lowest_price": 78.0})
    assert near["recommendation"] == "WAIT"        # 1.3% above the low is not "the lowest"
