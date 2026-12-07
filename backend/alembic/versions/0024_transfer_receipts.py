"""Verifiable client receipts for protective transfer decisions."""

import sqlalchemy as sa
from alembic import op

revision = "0024_transfer_receipts"
down_revision = "0023_contact_change_grace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "transfer_receipts",
        sa.Column("transaction_id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("decision_hash", sa.String(64), nullable=False),
        sa.Column("resolution_hash", sa.String(64)),
        sa.Column("signed_hash", sa.String(64)),
        sa.Column("public_key", sa.String(64)),
        sa.Column("signature", sa.String(128)),
        sa.UniqueConstraint("code", name="uq_transfer_receipts_code"),
    )


def downgrade() -> None:
    op.drop_table("transfer_receipts")
