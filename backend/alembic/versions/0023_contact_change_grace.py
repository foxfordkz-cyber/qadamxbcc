"""24-hour delay before an owner removes or silences a consented trusted contact."""

import sqlalchemy as sa
from alembic import op

revision = "0023_contact_change_grace"
down_revision = "0022_hub_outreach"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trusted_contacts", sa.Column("revoke_at", sa.DateTime(timezone=True)))
    op.add_column("trusted_contacts", sa.Column("mute_at", sa.DateTime(timezone=True)))
    op.add_column("trusted_contacts", sa.Column("change_notice", sa.String(8)))


def downgrade() -> None:
    op.drop_column("trusted_contacts", "change_notice")
    op.drop_column("trusted_contacts", "mute_at")
    op.drop_column("trusted_contacts", "revoke_at")
