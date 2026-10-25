"""products.mpn: the normalised manufacturer part number, so the same product read on another store is recognised (services/product_identity.py)."""
import sqlalchemy as sa
from alembic import op

revision = "0005_product_mpn"
down_revision = "0004_other_offer_price"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "products" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("products")}
    if "mpn" not in have:
        op.add_column("products", sa.Column("mpn", sa.String(40), nullable=True))
    if "ix_products_mpn" not in {i["name"] for i in inspector.get_indexes("products")}:
        op.create_index("ix_products_mpn", "products", ["mpn"])


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
