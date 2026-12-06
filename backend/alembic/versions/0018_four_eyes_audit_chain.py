"""Four-eyes approvals and the hash-chained audit ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0018_four_eyes_audit_chain"
down_revision = "0017_bank_session_context"
branch_labels = None
depends_on = None

GENESIS = "0" * 64


def upgrade() -> None:
    op.create_table(
        "soc_approvals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("proposed_by", sa.String(64), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.String(64)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_note", sa.String(200)),
        sa.CheckConstraint("state IN ('pending_approval', 'approved', 'rejected')", name="ck_soc_approvals_state"),
        sa.CheckConstraint("kind IN ('lift_flag', 'return_clear', 'stoplist_add')", name="ck_soc_approvals_kind"),
    )
    op.create_index("ix_soc_approvals_subject_id", "soc_approvals", ["subject_id"])
    op.create_index(
        "uq_soc_approvals_pending_subject",
        "soc_approvals",
        ["kind", "subject_id"],
        unique=True,
        postgresql_where=sa.text("state = 'pending_approval'"),
        sqlite_where=sa.text("state = 'pending_approval'"),
    )
    op.create_table(
        "audit_chain",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("record", sa.JSON(), nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("hash", name="uq_audit_chain_hash"),
    )
    head = op.create_table(
        "audit_chain_head",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.Column("last_hash", sa.String(64), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_audit_chain_head_single_row"),
    )
    op.bulk_insert(head, [{"id": 1, "last_seq": 0, "last_hash": GENESIS}])


def downgrade() -> None:
    op.drop_table("audit_chain_head")
    op.drop_table("audit_chain")
    op.drop_index("uq_soc_approvals_pending_subject", table_name="soc_approvals")
    op.drop_index("ix_soc_approvals_subject_id", table_name="soc_approvals")
    op.drop_table("soc_approvals")
