"""store_products.market_json: what the store itself showed for the person's country (price, delivery charge, delivery date, stock), by country."""
import sqlalchemy as sa
from alembic import op

revision = "0010_market_json"
down_revision = "0009_condition_grade"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "store_products" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("store_products")}
    if "market_json" not in have:
        op.add_column("store_products", sa.Column("market_json", sa.Text(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
