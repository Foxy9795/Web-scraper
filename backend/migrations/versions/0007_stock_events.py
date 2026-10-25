"""stock_events: changes in whether a listing could be bought, so the price chart can cut the line while a store is unavailable."""
import sqlalchemy as sa
from alembic import op

revision = "0007_stock_events"
down_revision = "0006_variants_json"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "stock_events" in set(inspector.get_table_names()):
        return
    op.create_table(
        "stock_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("store_product_id", sa.Integer(), sa.ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False),
        sa.Column("stock_status", sa.String(24), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_stock_events_store_product_id", "stock_events", ["store_product_id"])
    op.create_index("ix_stock_events_recorded_at", "stock_events", ["recorded_at"])


def downgrade() -> None:
    raise NotImplementedError("Table additions are not reverted automatically.")
