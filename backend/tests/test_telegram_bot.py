"""
test_telegram_bot.py — Tests for Interactive Telegram Bot Command Handling.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.telegram_bot import handle_telegram_command


@pytest.mark.asyncio
async def test_telegram_help_command(db_session: AsyncSession):
    reply = await handle_telegram_command("/help", 12345, db_session)
    assert "Welcome to PriceHound" in reply
    assert "/deals" in reply
    assert "/track" in reply


@pytest.mark.asyncio
async def test_telegram_deals_command(db_session: AsyncSession):
    reply = await handle_telegram_command("/deals", 12345, db_session)
    assert isinstance(reply, str)
    assert len(reply) > 0


@pytest.mark.asyncio
async def test_telegram_webhook_endpoint(client: AsyncClient):
    payload = {
        "update_id": 10001,
        "message": {
            "message_id": 1,
            "chat": {"id": 99999},
            "text": "/help"
        }
    }
    resp = await client.post("/api/v1/integrations/telegram/webhook", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "processed"
    assert "Welcome to PriceHound" in data["reply"]
