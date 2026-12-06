"""Duress PIN and the silent hold columns."""

import sqlalchemy as sa
from alembic import op

revision = "0021_duress_pin"
down_revision = "0020_client_rules_loans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "duress_pins",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("salt", sa.String(32), nullable=False),
        sa.Column("normal_hash", sa.String(64), nullable=False),
        sa.Column("duress_hash", sa.String(64), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("transactions", sa.Column("duress_state", sa.String(10)))
    op.add_column("transactions", sa.Column("duress_return_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("transactions", "duress_return_at")
    op.drop_column("transactions", "duress_state")
    op.drop_table("duress_pins")
