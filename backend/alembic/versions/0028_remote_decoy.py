"""Remote-control decoy: the stop-list accepts the decoy as a verified source."""

import sqlalchemy as sa
from alembic import op

revision = "0028_remote_decoy"
down_revision = "0027_jury_guardian"
branch_labels = None
depends_on = None

OLD = "'victim_complaint', 'guardian_scam', 'soc_hub', 'lookalike_registry', 'soc_officer'"
NEW = OLD + ", 'remote_decoy'"


def _source(values: str) -> None:
    default = op.f("ck_stoplist_reports_source")
    if op.get_bind().dialect.name == "postgresql":
        # The constraint's real name depends on how the table was first created (the naming
        # convention may have been applied on top of the explicit name), so find it by its
        # content instead of assuming it.
        found = [
            c["name"]
            for c in sa.inspect(op.get_bind()).get_check_constraints("stoplist_reports")
            if c["name"] and "victim_complaint" in (c.get("sqltext") or "")
        ]
        name = found[0] if found else default
        for existing in found:
            op.drop_constraint(op.f(existing), "stoplist_reports", type_="check")
        op.create_check_constraint(name, "stoplist_reports", f"source IN ({values})")
        return
    # SQLite: batch mode does not carry CHECK constraints over, so the rebuilt table
    # gets only the new one.
    with op.batch_alter_table("stoplist_reports", recreate="always") as batch:
        batch.create_check_constraint(default, f"source IN ({values})")


def upgrade() -> None:
    _source(NEW)


def downgrade() -> None:
    op.execute("DELETE FROM stoplist_reports WHERE source = 'remote_decoy'")
    _source(OLD)
