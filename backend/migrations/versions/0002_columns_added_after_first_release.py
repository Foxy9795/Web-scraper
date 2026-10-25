"""Add the columns that were bolted on with hand-written ALTER TABLE statements at startup (main.init_database), idempotently and on any dialect.

Each column is added only when missing, so databases that already have it (created by create_all or by the old startup code) are untouched.
"""
import re

import sqlalchemy as sa
from alembic import op

from app.scraper.offer_details import OFFER_DETAIL_COLUMNS

revision = "0002_columns_added_after_first_release"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def _sql_type(spec: str) -> sa.types.TypeEngine:
    spec = spec.upper()
    length = re.search(r"\((\d+)\)", spec)
    if spec.startswith("VARCHAR"):
        return sa.String(int(length.group(1))) if length else sa.String()
    return {"FLOAT": sa.Float(), "TEXT": sa.Text(), "DATETIME": sa.DateTime(), "BOOLEAN": sa.Boolean(), "INTEGER": sa.Integer()}[spec]


_S = sa.String


def _columns():
    """Fresh Column objects per call (a Column can only be attached to one table)."""
    return [
        ("store_products", sa.Column("winning_selector", _S(200))),
        ("store_products", sa.Column("last_html_snapshot", _S(4000))),
        ("store_products", sa.Column("discount_percent", sa.Float())),
        ("store_products", sa.Column("price_source", _S(32))),
        ("store_products", sa.Column("price_corroboration", _S(16))),
        ("store_products", sa.Column("stock_status", _S(16))),
        *[("store_products", sa.Column(name, _sql_type(sql))) for name, sql in OFFER_DETAIL_COLUMNS],
        ("products", sa.Column("images", sa.Text())),
        ("price_alerts", sa.Column("alert_type", _S(32), nullable=False, server_default="TARGET_PRICE")),
        ("price_alerts", sa.Column("threshold_value", sa.Float())),
        ("users", sa.Column("notification_channel", _S(50), server_default="email")),
        ("users", sa.Column("telegram_chat_id", _S(100))),
        ("users", sa.Column("webhook_url", _S(500))),
        ("users", sa.Column("preferred_currency", _S(10), nullable=False, server_default="USD")),
        ("users", sa.Column("digest_frequency", _S(20), nullable=False, server_default="instant")),
        ("users", sa.Column("api_key", _S(128))),
        ("users", sa.Column("api_key_created_at", sa.DateTime())),
        ("users", sa.Column("wishlist_share_token", _S(64))),
        ("users", sa.Column("wishlist_is_shared", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("product_groups", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"))),
        ("wishlists", sa.Column("is_claimed", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("wishlists", sa.Column("claimed_by_name", _S(100))),
        ("wishlists", sa.Column("claimed_at", sa.DateTime())),
    ]


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing_tables = set(inspector.get_table_names())
    for table, column in _columns():
        if table not in existing_tables:
            continue   # the baseline creates missing tables with the current columns
        have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
        if column.name not in have:
            op.add_column(table, column)


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
