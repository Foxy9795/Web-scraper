"""store_products.price_witness: JSON evidence of where the fetched page spells out the accepted price (scraper/provenance.py).

NULL = the price could not be located in the HTML (for example it came from a store API). Added only when missing, on any dialect.
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_price_witness"
down_revision = "0002_columns_added_after_first_release"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "store_products" not in set(inspector.get_table_names()):
        return   # the baseline creates a missing table with the current columns
    have = {c["name"] for c in inspector.get_columns("store_products")}
    if "price_witness" not in have:
        op.add_column("store_products", sa.Column("price_witness", sa.Text(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
