"""Remote-control decoy: the stop-list accepts the decoy as a verified source."""

from alembic import op

revision = "0028_remote_decoy"
down_revision = "0027_jury_guardian"
branch_labels = None
depends_on = None

OLD = "'victim_complaint', 'guardian_scam', 'soc_hub', 'lookalike_registry', 'soc_officer'"
NEW = OLD + ", 'remote_decoy'"
# 0019 passed name="ck_stoplist_reports_source" through the "ck_%(table_name)s_%(constraint_name)s"
# naming convention, so Postgres holds it under the doubled name. Keep that name; drop the short
# one too, in case a database was built another way.
NAME = "ck_stoplist_reports_ck_stoplist_reports_source"
SHORT = "ck_stoplist_reports_source"


def _source(values: str) -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE stoplist_reports DROP CONSTRAINT IF EXISTS {NAME}")
        op.execute(f"ALTER TABLE stoplist_reports DROP CONSTRAINT IF EXISTS {SHORT}")
        op.create_check_constraint(op.f(NAME), "stoplist_reports", f"source IN ({values})")
        return
    # SQLite: batch mode does not carry CHECK constraints over, so the rebuilt table
    # gets only the new one.
    with op.batch_alter_table("stoplist_reports", recreate="always") as batch:
        batch.create_check_constraint(op.f(NAME), f"source IN ({values})")


def upgrade() -> None:
    _source(NEW)


def downgrade() -> None:
    op.execute("DELETE FROM stoplist_reports WHERE source = 'remote_decoy'")
    _source(OLD)
