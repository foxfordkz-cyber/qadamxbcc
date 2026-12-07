"""Family rules: phone match, delayed removal, approval notices, code word hint."""

import sqlalchemy as sa
from alembic import op

revision = "0024_family_rules"
down_revision = "0023_bot_scan_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trusted_contacts", sa.Column("phone_hash", sa.String(64)))
    op.add_column("trusted_contacts", sa.Column("phone_verified_at", sa.DateTime(timezone=True)))
    op.add_column("trusted_contacts", sa.Column("removal_at", sa.DateTime(timezone=True)))
    op.create_table(
        "family_notices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("trusted_contacts.id"), nullable=False),
        sa.Column("subject_id", sa.Uuid(), sa.ForeignKey("trusted_contacts.id"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("message_id", sa.String(32)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("contact_id", "subject_id", "kind", name="uq_family_notice"),
    )
    op.create_table(
        "family_code_words",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("hint", sa.String(80), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("family_code_words")
    op.drop_table("family_notices")
    op.drop_column("trusted_contacts", "removal_at")
    op.drop_column("trusted_contacts", "phone_verified_at")
    op.drop_column("trusted_contacts", "phone_hash")
