"""Client rules, credit lock and the synthetic loan simulator."""

import sqlalchemy as sa
from alembic import op

revision = "0020_client_rules_loans"
down_revision = "0019_recipient_stoplist"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_rules",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("max_new_recipient_kzt", sa.Numeric(18, 2)),
        sa.Column("night_transfers_off", sa.Boolean(), nullable=False),
        sa.Column("credit_lock", sa.Boolean(), nullable=False),
        sa.Column("credit_lock_off_at", sa.DateTime(timezone=True)),
        sa.Column("pending", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "synthetic_loans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount_kzt", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_synthetic_loans_owner_created", "synthetic_loans", ["owner_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_synthetic_loans_owner_created", table_name="synthetic_loans")
    op.drop_table("synthetic_loans")
    op.drop_table("client_rules")
