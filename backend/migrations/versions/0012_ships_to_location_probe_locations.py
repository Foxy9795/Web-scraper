"""store_products.ships_to_location / location_used (a can't-ship notice is a location fact, not stock) and the probe_locations table (owner's fallback delivery postcodes)."""
import sqlalchemy as sa
from alembic import op

revision = "0012_ships_to_location"
down_revision = "0011_price_confirmations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "store_products" in tables:
        have = {c["name"] for c in inspector.get_columns("store_products")}
        for name, kind in (("ships_to_location", sa.Boolean()), ("location_used", sa.String(80))):
            if name not in have:
                op.add_column("store_products", sa.Column(name, kind, nullable=True))
    if "probe_locations" not in tables:
        op.create_table(
            "probe_locations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("label", sa.String(60), nullable=False),
            sa.Column("country", sa.String(2), nullable=False),
            sa.Column("postcode", sa.String(16), nullable=False),
            sa.Column("city", sa.String(100)),
            sa.Column("use_for", sa.String(40), nullable=False, server_default="amazon"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_probe_locations_user_id", "probe_locations", ["user_id"])


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
