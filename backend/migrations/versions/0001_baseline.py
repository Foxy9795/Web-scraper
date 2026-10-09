"""Baseline: create every table that does not exist yet.

Databases created by earlier releases (SQLAlchemy create_all, no alembic_version table) already have these tables; checkfirst makes this a no-op
for them, so they are simply stamped and continue with the column migrations below.
"""
from alembic import op

from app.models.base import Base

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    raise NotImplementedError("The baseline cannot be downgraded: it would drop all data.")
