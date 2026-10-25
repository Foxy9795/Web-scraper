"""addresses and shipping_profiles (the user's delivery places and forwarder / courier fee entries), plus the delivery and return facts on listings."""
import sqlalchemy as sa
from alembic import op

revision = "0008_addresses_shipping"
down_revision = "0007_stock_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "addresses" not in tables:
        op.create_table(
            "addresses",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("label", sa.String(60), nullable=False),
            sa.Column("recipient", sa.String(120)),
            sa.Column("line1", sa.String(200)),
            sa.Column("line2", sa.String(200)),
            sa.Column("city", sa.String(100)),
            sa.Column("state", sa.String(100)),
            sa.Column("postal_code", sa.String(16), nullable=False),
            sa.Column("country", sa.String(2), nullable=False),
            sa.Column("phone", sa.String(32)),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_addresses_user_id", "addresses", ["user_id"])
    if "shipping_profiles" not in tables:
        op.create_table(
            "shipping_profiles",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(80), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False, server_default="forwarder"),
            sa.Column("rates_url", sa.String(500)),
            sa.Column("ship_from_country", sa.String(2)),
            sa.Column("ship_to_country", sa.String(2)),
            sa.Column("currency", sa.String(10), nullable=False, server_default="USD"),
            sa.Column("fee_flat", sa.Float()),
            sa.Column("fee_per_kg", sa.Float()),
            sa.Column("fee_percent_of_price", sa.Float()),
            sa.Column("notes", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_shipping_profiles_user_id", "shipping_profiles", ["user_id"])
    if "store_products" in tables:
        have = {c["name"] for c in inspector.get_columns("store_products")}
        wanted = [
            ("return_days", sa.Integer()), ("return_policy_text", sa.String(200)), ("delivery_min_days", sa.Integer()), ("delivery_max_days", sa.Integer()),
            ("delivery_text", sa.String(200)), ("delivery_location_text", sa.String(80)), ("delivery_observed_at", sa.DateTime(timezone=True)), ("ships_to_postal", sa.Boolean()),
        ]
        for name, kind in wanted:
            if name not in have:
                op.add_column("store_products", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Additions are not reverted automatically.")
