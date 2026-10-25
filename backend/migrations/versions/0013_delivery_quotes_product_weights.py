"""delivery_quotes (one row per leg of a store -> destination delivery, with its basis) and product_weights (automatically extracted parcel weight)."""
import sqlalchemy as sa
from alembic import op

revision = "0013_delivery_quotes"
down_revision = "0012_ships_to_location"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "delivery_quotes" not in tables:
        op.create_table(
            "delivery_quotes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("store_product_id", sa.Integer(), sa.ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dest_key", sa.String(40), nullable=False),
            sa.Column("leg", sa.String(24), nullable=False),
            sa.Column("provider", sa.String(80), nullable=False, server_default=""),
            sa.Column("amount", sa.Float()),
            sa.Column("currency", sa.String(10)),
            sa.Column("min_days", sa.Integer()),
            sa.Column("max_days", sa.Integer()),
            sa.Column("ships", sa.Boolean()),
            sa.Column("basis", sa.String(24), nullable=False),
            sa.Column("inputs_json", sa.Text()),
            sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True)),
        )
        op.create_index("ix_delivery_quotes_store_product_id", "delivery_quotes", ["store_product_id"])
        op.create_index("ix_delivery_quote_lookup", "delivery_quotes", ["store_product_id", "dest_key", "leg"])
    if "product_weights" not in tables:
        op.create_table(
            "product_weights",
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("weight_kg", sa.Float()),
            sa.Column("weight_kind", sa.String(16)),
            sa.Column("dims_cm_json", sa.String(80)),
            sa.Column("source", sa.String(80)),
            sa.Column("status", sa.String(16), nullable=False, server_default="not_stated"),
            sa.Column("spread_pct", sa.Float()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    raise NotImplementedError("Table additions are not reverted automatically.")
