"""Alert channels: Telegram / webhook routing, and a channel that is not configured must say so instead of pretending to deliver."""
import asyncio

from app.services import notify

ARGS = dict(product_title="RTX 5060 Ti", target_price=800.0, current_price=790.0, store_name="B&H", url="https://bhphotovideo.com/x", currency="USD")


def test_telegram_without_a_bot_token_is_not_reported_as_sent(monkeypatch):
    monkeypatch.setattr(notify.settings, "TELEGRAM_BOT_TOKEN", "")
    assert asyncio.run(notify.send_telegram_alert(chat_id="123", **ARGS)) is False


def test_dispatch_routes_to_the_chosen_channel(monkeypatch):
    seen = []

    async def tg(**k):
        seen.append(("telegram", k["chat_id"]))
        return True

    async def wh(**k):
        seen.append(("webhook", k["webhook_url"]))
        return True

    async def em(**k):
        seen.append(("email", k["to_email"]))
        return True

    monkeypatch.setattr(notify, "send_telegram_alert", tg)
    monkeypatch.setattr(notify, "send_webhook_alert", wh)
    monkeypatch.setattr(notify, "send_email_alert", em)
    assert asyncio.run(notify.dispatch_alert("telegram", telegram_chat_id="42", user_email="a@b.c", **ARGS))
    assert asyncio.run(notify.dispatch_alert("webhook", webhook_url="https://hooks.example.com/x", user_email="a@b.c", **ARGS))
    assert asyncio.run(notify.dispatch_alert("telegram", telegram_chat_id=None, user_email="a@b.c", **ARGS))   # no chat id: falls back to email
    assert seen == [("telegram", "42"), ("webhook", "https://hooks.example.com/x"), ("email", "a@b.c")]
