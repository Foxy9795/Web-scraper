"""Export and erase the personal data of one account.

Personal = every row that belongs to the user (any table with a `user_id` column: addresses, alerts, purchases, notes, digests, groups, wishlist, spec alerts, probe locations,
stored browser sessions) plus the contact fields on the account itself (webhook, Telegram, interests, API key, share token). The tracked PRODUCTS, their listings and the price
history are public store data, not personal data: they stay. The account stays too (so the person can still sign in); only its contact fields are cleared.

The export never includes secrets: password hash, API key, share token and stored browser sessions are left out, and the webhook URL is reduced to its host.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Dict, List
from urllib.parse import urlparse

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base
from app.models.user import User

_SECRET_TABLES = {"vault_sessions"}                # encrypted browser sessions: erased, never exported
_SECRET_COLUMNS = {"hashed_password", "api_key", "wishlist_share_token", "cookies", "encrypted_cookies", "token"}


def _user_tables():
    out = []
    for table in Base.metadata.sorted_tables:
        if "user_id" in table.c and table.name != "users":
            out.append(table)
    return out


def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return value


async def export_personal_data(db: AsyncSession, user: User) -> Dict[str, Any]:
    account = {
        "email": user.email, "full_name": user.full_name, "preferred_currency": user.preferred_currency, "notification_channel": user.notification_channel,
        "telegram_chat_id_set": bool(user.telegram_chat_id), "webhook_host": (urlparse(user.webhook_url).hostname if user.webhook_url else None),
        "interests": user.interests, "digest_frequency": user.digest_frequency, "api_key_set": bool(user.api_key),
    }
    data: Dict[str, List[dict]] = {}
    for table in _user_tables():
        if table.name in _SECRET_TABLES:
            continue
        rows = (await db.execute(select(table).where(table.c.user_id == user.id))).mappings().all()
        if rows:
            data[table.name] = [{k: _plain(v) for k, v in dict(r).items() if k not in _SECRET_COLUMNS} for r in rows]
    return {"exported_at": datetime.utcnow().isoformat() + "Z", "account": account, "tables": data, "note": "Tracked products, store listings and price history are public store data and are not part of this export."}


async def erase_personal_data(db: AsyncSession, user: User) -> Dict[str, int]:
    """Deletes the user's rows in every user-owned table (and the child rows that hang from exactly those rows) and clears the account's contact fields. Returns the number of
    rows removed per table. Rows of other users, and children of rows that are not the user's, are never touched.

    NOT erased here: the daily database backups, the on-disk stores (all_scraped, extension_pages, logs, image cache) and the browser's own storage; the response says so."""
    removed: Dict[str, int] = {}
    tables = _user_tables()
    owned_ids: Dict[str, list] = {}
    for table in tables:
        if "id" in table.c:
            owned_ids[table.name] = list((await db.execute(select(table.c.id).where(table.c.user_id == user.id))).scalars().all())
    # 1. children (tables without a user_id of their own) of exactly the user's rows
    for parent in tables:
        ids = owned_ids.get(parent.name)
        if not ids:
            continue
        for child in Base.metadata.sorted_tables:
            if child is parent or "user_id" in child.c:
                continue
            for fk in child.foreign_keys:
                if fk.column.table is parent and fk.column.name == "id":
                    result = await db.execute(delete(child).where(child.c[fk.parent.name].in_(ids)))
                    if result.rowcount:
                        removed[child.name] = removed.get(child.name, 0) + result.rowcount
    # 2. the user's own rows, children before parents
    for table in reversed(tables):
        result = await db.execute(delete(table).where(table.c.user_id == user.id))
        if result.rowcount:
            removed[table.name] = removed.get(table.name, 0) + result.rowcount
    await db.execute(update(User).where(User.id == user.id).values(
        webhook_url=None, telegram_chat_id=None, interests=None, api_key=None, api_key_created_at=None, wishlist_share_token=None, wishlist_is_shared=False, notification_channel="email"))
    await db.commit()
    return removed


def as_json_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, indent=1, ensure_ascii=False, default=str).encode("utf-8")
