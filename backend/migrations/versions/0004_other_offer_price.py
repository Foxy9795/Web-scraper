"""store_products.other_offer_price: another seller's offer when the store itself has no buy box (Amazon "1 option New X"). NULL = none stated."""
import sqlalchemy as sa
from alembic import op

revision = "0004_other_offer_price"
down_revision = "0003_price_witness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "store_products" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("store_products")}
    if "other_offer_price" not in have:
        op.add_column("store_products", sa.Column("other_offer_price", sa.Float(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
