"""
tests/test_turnstile_solver.py — Verification suite for Zero-API Cloudflare Turnstile & Free Proxy Gateway.
"""

import asyncio
import json
import math
import os
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.scraper.modules.free_proxy_pool import FreeProxyPool, free_proxy_pool
from app.scraper.proxy_rotator import VettedProxyManager, infer_target_country, proxy_manager
from app.scraper.solvers.turnstile_solver import (
    CFClearanceStore,
    TurnstileMode,
    TurnstileResult,
    TurnstileSolver,
    clearance_store,
    generate_turnstile_trajectory,
    turnstile_solver,
)
from app.scraper.solvers.universal_captcha_solver import (
    ChallengeType,
    SolveResult,
    UniversalCaptchaSolver,
    universal_captcha_solver,
)


# ============================================================================
# 1. Turnstile Trajectory Physics & Kinematics Tests
# ============================================================================

def test_turnstile_trajectory_minimum_jerk_properties():
    """Verify minimum-jerk trajectory starts at origin, ends at target, and has non-zero steps."""
    start_x, start_y = 100.0, 100.0
    target_x, target_y = 500.0, 400.0

    path = generate_turnstile_trajectory(start_x, start_y, target_x, target_y, steps=30)
    assert len(path) >= 20

    # Start point is close to start coordinates
    first_x, first_y, _ = path[0]
    assert math.isclose(first_x, start_x, abs_tol=1.0)
    assert math.isclose(first_y, start_y, abs_tol=1.0)

    # End point is within tolerance of target coordinates
    last_x, last_y, _ = path[-1]
    assert math.isclose(last_x, target_x, abs_tol=2.0)
    assert math.isclose(last_y, target_y, abs_tol=2.0)

    # Velocity profile: inter-step delays should all be positive and reasonable
    for _, _, delay in path:
        assert 0.001 < delay < 0.2


def test_turnstile_trajectory_close_distance():
    """Verify close distance returns minimal step trajectory."""
    path = generate_turnstile_trajectory(100.0, 100.0, 102.0, 101.0)
    assert len(path) == 1
    assert path[0][0] == 102.0
    assert path[0][1] == 101.0


# ============================================================================
# 2. Turnstile Mode Detection Tests
# ============================================================================

@pytest.mark.asyncio
async def test_detect_mode_already_solved():
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value="0.xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")

    solver = TurnstileSolver()
    mode = await solver.detect_mode(mock_page)
    assert mode == TurnstileMode.SOLVED


@pytest.mark.asyncio
async def test_detect_mode_iuam_interstitial():
    mock_page = AsyncMock()
    # No token
    mock_page.evaluate = AsyncMock(return_value="")
    mock_page.title = AsyncMock(return_value="Just a moment... | Cloudflare")

    solver = TurnstileSolver()
    mode = await solver.detect_mode(mock_page)
    assert mode == TurnstileMode.IUAM_5S


@pytest.mark.asyncio
async def test_detect_mode_interactive():
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value="")
    mock_page.title = AsyncMock(return_value="Store Verification")

    mock_frame = AsyncMock()
    mock_frame.url = "https://challenges.cloudflare.com/cdn-cgi/challenge-platform/h/b/turnstile/v0/api.js"
    mock_checkbox = AsyncMock()
    mock_checkbox.is_visible = AsyncMock(return_value=True)
    mock_frame.query_selector = AsyncMock(return_value=mock_checkbox)

    mock_page.frames = [mock_frame]

    solver = TurnstileSolver()
    mode = await solver.detect_mode(mock_page)
    assert mode == TurnstileMode.INTERACTIVE


@pytest.mark.asyncio
async def test_detect_mode_non_interactive():
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value="")
    mock_page.title = AsyncMock(return_value="Store Verification")

    mock_frame = AsyncMock()
    mock_frame.url = "https://challenges.cloudflare.com/cdn-cgi/challenge-platform/managed"
    # No visible checkbox
    mock_frame.query_selector = AsyncMock(return_value=None)
    mock_page.frames = [mock_frame]

    with patch.object(TurnstileSolver, "_has_interactive_elements", AsyncMock(return_value=False)):
        solver = TurnstileSolver()
        mode = await solver.detect_mode(mock_page)
        assert mode == TurnstileMode.NON_INTERACTIVE


@pytest.mark.asyncio
async def test_detect_mode_none():
    mock_page = AsyncMock()
    mock_page.evaluate = AsyncMock(return_value="")
    mock_page.title = AsyncMock(return_value="Regular Product Title")
    mock_page.frames = []

    solver = TurnstileSolver()
    mode = await solver.detect_mode(mock_page)
    assert mode == TurnstileMode.NONE


# ============================================================================
# 3. Turnstile Resolution & Solve Flow Tests
# ============================================================================

@pytest.mark.asyncio
async def test_turnstile_solve_interactive_success():
    mock_page = AsyncMock()
    mock_page.url = "https://www.target.com/p/item-123"

    solver = TurnstileSolver()

    with patch.object(solver, "detect_mode", AsyncMock(return_value=TurnstileMode.INTERACTIVE)), \
         patch.object(solver, "_locate_checkbox_coordinates", AsyncMock(return_value=(150.0, 220.0))), \
         patch.object(solver, "_execute_human_click", AsyncMock()), \
         patch.object(solver, "_poll_for_resolution", AsyncMock(return_value=(True, "tok_valid_12345678901234567890", "cf_clear_abc"))), \
         patch.object(solver, "_harvest_and_cache", AsyncMock()):

        result = await solver.solve(mock_page, timeout_seconds=10.0)
        assert result.success is True
        assert result.mode == "interactive"
        assert result.token == "tok_valid_12345678901234567890"
        assert result.cf_clearance == "cf_clear_abc"


@pytest.mark.asyncio
async def test_turnstile_solve_iuam_background_success():
    mock_page = AsyncMock()
    mock_page.url = "https://www.adorama.com/item"

    solver = TurnstileSolver()

    with patch.object(solver, "detect_mode", AsyncMock(return_value=TurnstileMode.IUAM_5S)), \
         patch.object(solver, "_poll_for_resolution", AsyncMock(return_value=(True, "tok_iuam_pass_1234567890123456", "clear_val"))), \
         patch.object(solver, "_harvest_and_cache", AsyncMock()):

        result = await solver.solve(mock_page, timeout_seconds=10.0)
        assert result.success is True
        assert result.mode == "iuam_5s"
        assert result.token == "tok_iuam_pass_1234567890123456"


# ============================================================================
# 4. UniversalCaptchaSolver Integration Tests
# ============================================================================

@pytest.mark.asyncio
async def test_universal_captcha_solver_delegates_to_turnstile():
    mock_page = AsyncMock()
    mock_page.url = "https://ao.com/product/123"

    mock_ts_result = TurnstileResult(
        success=True,
        mode="interactive",
        duration_seconds=1.45,
        token="cf_tok_abc_1234567890123456",
        cf_clearance="cf_clear_xyz"
    )

    with patch.object(turnstile_solver, "solve", AsyncMock(return_value=mock_ts_result)), \
         patch.object(universal_captcha_solver, "inspect_page", AsyncMock(return_value=MagicMock(challenge_type=ChallengeType.CLOUDFLARE_TURNSTILE, sitekey=None))):

        res = await universal_captcha_solver.solve_page(mock_page)
        assert res.success is True
        assert res.challenge_type == "cloudflare_turnstile"
        assert res.method_used == "turnstile_interactive"
        assert res.token == "cf_tok_abc_1234567890123456"


# ============================================================================
# 5. Clearance Token Store & Cache Tests
# ============================================================================

def test_cf_clearance_store_roundtrip(tmp_path):
    store = CFClearanceStore(ttl_seconds=300)
    store.CACHE_FILE = tmp_path / "test_cf_cache.json"

    assert store.get("target.com") is None

    store.put(
        domain_or_url="https://www.target.com/item",
        cf_clearance="token_clear_123",
        cookies={"cf_clearance": "token_clear_123", "session": "s1"},
        user_agent="Mozilla/5.0 Chrome/124.0.0.0"
    )

    cached = store.get("target.com")
    assert cached is not None
    assert cached["cf_clearance"] == "token_clear_123"
    assert cached["cookies"]["session"] == "s1"
    assert cached["user_agent"] == "Mozilla/5.0 Chrome/124.0.0.0"


# ============================================================================
# 6. Free Proxy Pool & VettedProxyManager Integration Tests
# ============================================================================

@pytest.mark.asyncio
async def test_free_proxy_pool_get_and_country_tagging():
    pool = FreeProxyPool(max_pool_size=10, cache_ttl_seconds=300)
    pool._working_proxies = [
        {"proxy": "http://1.2.3.4:8080", "latency_ms": 150, "country": "US", "verified_at": time.time()},
        {"proxy": "http://5.6.7.8:8080", "latency_ms": 220, "country": "UK", "verified_at": time.time()},
        {"proxy": "http://9.10.11.12:8080", "latency_ms": 90, "country": "DE", "verified_at": time.time()},
    ]

    assert pool.has_proxies is True
    # US country filter returns US proxy
    us_proxy = pool.get_proxy(target_country="US")
    assert us_proxy == "http://1.2.3.4:8080"

    # UK filter returns UK proxy
    uk_proxy = pool.get_proxy(target_country="UK")
    assert uk_proxy == "http://5.6.7.8:8080"


@pytest.mark.asyncio
async def test_vetted_proxy_manager_falls_back_to_free_pool(monkeypatch):
    from app.core.config import settings as _settings
    monkeypatch.setattr(_settings, "ENABLE_FREE_PROXIES", True, raising=False)      # the logic under test; the default of the setting is the owner's choice
    pm = VettedProxyManager()
    pm._pool = []  # No custom paid proxies

    # Mock free proxy pool having US proxy
    with patch.object(free_proxy_pool, "get_proxy", return_value="http://192.168.1.1:8080"):
        proxy = pm.get_proxy("target.com")
        assert proxy == "http://192.168.1.1:8080"


def test_requires_us_proxy_with_free_pool_enabled(monkeypatch):
    from app.core.config import settings as _settings
    monkeypatch.setattr(_settings, "ENABLE_FREE_PROXIES", True, raising=False)
    pm = VettedProxyManager()
    pm._pool = []  # No custom proxies

    # With free proxies enabled, US domains return True
    assert pm.requires_us_proxy("target.com") is True
    assert pm.requires_us_proxy("walmart.com") is True
    assert pm.requires_us_proxy("bestbuy.com") is True
    # Non-US domain returns False
    assert pm.requires_us_proxy("amazon.de") is False
