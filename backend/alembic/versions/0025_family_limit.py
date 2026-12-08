"""Family protection: per-client limit for transfers to a new recipient."""

import sqlalchemy as sa
from alembic import op

revision = "0025_family_limit"
down_revision = "0024_transfer_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("family_approval_policy", sa.Column("limit_kzt", sa.Numeric(18, 2)))


def downgrade() -> None:
    op.drop_column("family_approval_policy", "limit_kzt")
