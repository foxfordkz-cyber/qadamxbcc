"""Hashes of Telegram scam checks, used for the per-chat rate limit."""

import sqlalchemy as sa
from alembic import op

revision = "0025_bot_scan_checks"
down_revision = "0024_transfer_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bot_scan_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("chat_hash", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("verdict", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bot_scan_chat_time", "bot_scan_checks", ["chat_hash", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_bot_scan_chat_time", table_name="bot_scan_checks")
    op.drop_table("bot_scan_checks")
