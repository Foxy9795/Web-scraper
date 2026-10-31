"""users.interests: the New arrivals categories the person chose (JSON list); NULL = never asked."""
import sqlalchemy as sa
from alembic import op

revision = "0014_user_interests"
down_revision = "0013_delivery_quotes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "interests" not in cols:
        with op.batch_alter_table("users") as batch:
            batch.add_column(sa.Column("interests", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("interests")
