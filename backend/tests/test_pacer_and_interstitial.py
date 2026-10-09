import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from app.scraper.pacer import (
    generate_bezier_points,
    ADJACENT_KEYS,
    simulate_human_mouse_movement,
    simulate_human_click,
    simulate_human_typing,
    wait_for_interstitial_and_transition,
)


def test_bezier_points_generation():
    points = generate_bezier_points((100, 100), (500, 500), steps=20)
    assert len(points) == 21
    assert abs(points[0][0] - 100) <= 4
    assert abs(points[0][1] - 100) <= 4
    assert abs(points[-1][0] - 500) <= 5
    assert abs(points[-1][1] - 500) <= 5



def test_adjacent_keys_mapping():
    assert 'a' in ADJACENT_KEYS
    assert 's' in ADJACENT_KEYS['a']
    assert '1' in ADJACENT_KEYS
    assert len(ADJACENT_KEYS) >= 26


@pytest.mark.asyncio
async def test_human_typing_simulation():
    mock_page = MagicMock()
    mock_page.mouse = MagicMock()
    mock_page.mouse.move = AsyncMock()
    mock_page.mouse.down = AsyncMock()
    mock_page.mouse.up = AsyncMock()
    mock_page.keyboard = MagicMock()
    mock_page.keyboard.type = AsyncMock()
    mock_page.keyboard.press = AsyncMock()
    
    mock_el = MagicMock()
    mock_el.bounding_box = AsyncMock(return_value={"x": 100, "y": 200, "width": 150, "height": 30})
    mock_page.query_selector = AsyncMock(return_value=mock_el)

    res = await simulate_human_typing(mock_page, "input#search", "rtx 4070", clear_first=True)
    assert res is True
    assert mock_page.keyboard.type.call_count >= len("rtx 4070")


@pytest.mark.asyncio
async def test_interstitial_transition_detection():
    mock_page = MagicMock()
    mock_page.mouse = MagicMock()
    mock_page.mouse.move = AsyncMock()
    mock_page.evaluate = AsyncMock()
    mock_page.title = AsyncMock(side_effect=["Just a moment...", "MSI GeForce RTX 4070 - Newegg.com"])
    mock_page.url = "https://www.newegg.com/p/N82E16814137798"
    mock_page.query_selector = AsyncMock(return_value=None)
    mock_page.content = AsyncMock(return_value="<html><body><div class='product-pane'><h1>MSI RTX 4070</h1><li class='price-current'>$599.99</li></div></body></html>")

    res = await wait_for_interstitial_and_transition(mock_page, "newegg.com", max_wait_seconds=5.0)
    assert res is True
