"""Temporary jury guardians for the stage demo."""

import sqlalchemy as sa
from alembic import op

revision = "0027_jury_guardian"
down_revision = "0026_family_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trusted_contacts",
        sa.Column("is_jury", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("trusted_contacts", "is_jury")
