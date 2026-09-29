"""
PriceHound Gen 6 — Database Schema Sync & Migration Script.
Safely adds missing columns and tables to the active SQLite database without data loss.
"""

import sys
import os
import sqlite3

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import engine
from app.models.base import Base
# Import all models so Base.metadata knows about them
import app.models

async def migrate():
    db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "pricehound.db"))
    print(f"Applying schema synchronization to {db_path}...")

    # 1. Create missing tables via SQLAlchemy async engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("[✓] SQLAlchemy Base.metadata.create_all completed.")

    # 2. Add missing columns to users & wishlists via SQLite ALTER TABLE
    con = sqlite3.connect(db_path)
    cur = con.cursor()

    # Users table columns
    user_cols = {row[1] for row in cur.execute("PRAGMA table_info(users)").fetchall()}
    columns_to_add_users = [
        ("digest_frequency", "VARCHAR(20) DEFAULT 'daily'"),
        ("api_key", "VARCHAR(64)"),
        ("api_key_created_at", "DATETIME"),
        ("wishlist_share_token", "VARCHAR(64)"),
        ("wishlist_is_shared", "BOOLEAN DEFAULT 0"),
    ]
    for col_name, col_def in columns_to_add_users:
        if col_name not in user_cols:
            print(f"  Adding users.{col_name}...")
            cur.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

    # Unique indexes
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_api_key ON users(api_key) WHERE api_key IS NOT NULL")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_wishlist_share_token ON users(wishlist_share_token) WHERE wishlist_share_token IS NOT NULL")

    # Wishlists table columns
    wishlist_cols = {row[1] for row in cur.execute("PRAGMA table_info(wishlists)").fetchall()}
    columns_to_add_wishlists = [
        ("is_claimed", "BOOLEAN DEFAULT 0"),
        ("claimed_by_name", "VARCHAR(100)"),
        ("claimed_at", "DATETIME"),
    ]
    for col_name, col_def in columns_to_add_wishlists:
        if col_name not in wishlist_cols:
            print(f"  Adding wishlists.{col_name}...")
            cur.execute(f"ALTER TABLE wishlists ADD COLUMN {col_name} {col_def}")

    con.commit()
    con.close()
    print("[✓] Database schema migration successfully applied.")

if __name__ == "__main__":
    import asyncio
    asyncio.run(migrate())
