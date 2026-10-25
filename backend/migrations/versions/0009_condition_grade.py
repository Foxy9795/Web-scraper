"""store_products.condition_grade: how used a used / refurbished offer is, in the store's words ("very good", "acceptable")."""
import sqlalchemy as sa
from alembic import op

revision = "0009_condition_grade"
down_revision = "0008_addresses_shipping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "store_products" not in set(inspector.get_table_names()):
        return
    have = {c["name"] for c in inspector.get_columns("store_products")}
    if "condition_grade" not in have:
        op.add_column("store_products", sa.Column("condition_grade", sa.String(24), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Column additions are not reverted automatically.")
