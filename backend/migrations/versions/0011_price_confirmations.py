"""price_histories.confirmed_until / confirm_count: unchanged re-reads extend the last row instead of adding one."""
import sqlalchemy as sa
from alembic import op

revision = "0011_price_confirmations"
down_revision = "0010_market_json"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "price_histories" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("price_histories")}
    if "confirmed_until" not in have:
        op.add_column("price_histories", sa.Column("confirmed_until", sa.DateTime(timezone=True), nullable=True))
    if "confirm_count" not in have:
        op.add_column("price_histories", sa.Column("confirm_count", sa.Integer(), nullable=True, server_default="0"))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
