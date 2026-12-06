"""Shared recipient stop-list: independent reports and approved, expiring entries."""

import sqlalchemy as sa
from alembic import op

revision = "0019_recipient_stoplist"
down_revision = "0018_four_eyes_audit_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stoplist_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("reporter_key", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("recipient_id", "source", "reporter_key", name="uq_stoplist_report"),
        sa.CheckConstraint(
            "source IN ('victim_complaint', 'guardian_scam', 'soc_hub', "
            "'lookalike_registry', 'soc_officer')",
            name="ck_stoplist_reports_source",
        ),
    )
    op.create_index("ix_stoplist_reports_recipient_id", "stoplist_reports", ["recipient_id"])
    op.create_table(
        "stoplist_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("renewals", sa.Integer(), nullable=False),
        sa.Column("closed_by", sa.String(64)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("state IN ('active', 'expired', 'removed')", name="ck_stoplist_entries_state"),
    )
    op.create_index("ix_stoplist_entries_recipient_id", "stoplist_entries", ["recipient_id"])
    op.create_index(
        "uq_stoplist_active_recipient",
        "stoplist_entries",
        ["recipient_id"],
        unique=True,
        postgresql_where=sa.text("state = 'active'"),
        sqlite_where=sa.text("state = 'active'"),
    )


def downgrade() -> None:
    op.drop_index("uq_stoplist_active_recipient", table_name="stoplist_entries")
    op.drop_index("ix_stoplist_entries_recipient_id", table_name="stoplist_entries")
    op.drop_table("stoplist_entries")
    op.drop_index("ix_stoplist_reports_recipient_id", table_name="stoplist_reports")
    op.drop_table("stoplist_reports")
