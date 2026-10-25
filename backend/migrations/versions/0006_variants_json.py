"""store_products.variants_json: the variants and offer extras the store page declared when it was read (services/variants_store.py). NULL = not read yet."""
import sqlalchemy as sa
from alembic import op

revision = "0006_variants_json"
down_revision = "0005_product_mpn"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "store_products" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("store_products")}
    if "variants_json" not in have:
        op.add_column("store_products", sa.Column("variants_json", sa.Text(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
