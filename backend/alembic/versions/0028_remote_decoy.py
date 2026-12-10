"""Remote-control decoy: the stop-list accepts the decoy as a verified source."""

from alembic import op

revision = "0028_remote_decoy"
down_revision = "0027_jury_guardian"
branch_labels = None
depends_on = None

OLD = "'victim_complaint', 'guardian_scam', 'soc_hub', 'lookalike_registry', 'soc_officer'"
NEW = OLD + ", 'remote_decoy'"


def _source(values: str) -> None:
    name = op.f("ck_stoplist_reports_source")
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(name, "stoplist_reports", type_="check")
        op.create_check_constraint(name, "stoplist_reports", f"source IN ({values})")
        return
    # SQLite: batch mode does not carry CHECK constraints over, so the rebuilt table
    # gets only the new one.
    with op.batch_alter_table("stoplist_reports", recreate="always") as batch:
        batch.create_check_constraint(name, f"source IN ({values})")


def upgrade() -> None:
    _source(NEW)


def downgrade() -> None:
    op.execute("DELETE FROM stoplist_reports WHERE source = 'remote_decoy'")
    _source(OLD)
