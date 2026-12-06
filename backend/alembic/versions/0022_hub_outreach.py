"""Callback tasks and Telegram warnings for clients who paid a blocked hub."""

import sqlalchemy as sa
from alembic import op

revision = "0022_hub_outreach"
down_revision = "0021_duress_pin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "outreach_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("hub_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("via", sa.String(8), nullable=False),
        sa.Column("drop_id", sa.Uuid()),
        sa.Column("payments", sa.Integer(), nullable=False),
        sa.Column("total_kzt", sa.Numeric(18, 2), nullable=False),
        sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("outcome", sa.String(16)),
        sa.Column("closed_by", sa.String(64)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("hub_id", "client_id", name="uq_outreach_hub_client"),
    )
    op.create_index("ix_outreach_tasks_client_id", "outreach_tasks", ["client_id"])
    op.create_index("ix_outreach_queue", "outreach_tasks", ["state", "priority"])
    op.create_table(
        "outreach_notices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("outreach_tasks.id"), nullable=False),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("trusted_contacts.id"), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("message_id", sa.String(32)),
        sa.Column("error_code", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("task_id", "contact_id", name="uq_outreach_task_contact"),
    )
    op.create_index("ix_outreach_notices_task_id", "outreach_notices", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_outreach_notices_task_id", table_name="outreach_notices")
    op.drop_table("outreach_notices")
    op.drop_index("ix_outreach_queue", table_name="outreach_tasks")
    op.drop_index("ix_outreach_tasks_client_id", table_name="outreach_tasks")
    op.drop_table("outreach_tasks")
