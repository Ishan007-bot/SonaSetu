"""Wastage ranges (build.md 5.5; M9).

wastage_params gains sigma_logit (the per-return noise of the process, needed by the online update between fits)
and source (which sampler fitted it). One row per process with karigar_id = 00000000-0000-0000-0000-000000000000
holds the process-level prior used for a karigar with no history yet.

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE wastage_params ADD COLUMN sigma_logit REAL")
    op.execute("ALTER TABLE wastage_params ADD COLUMN source TEXT")
    op.execute("CREATE INDEX IF NOT EXISTS ledger_order_kind ON ledger_entries (order_id, kind)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ledger_order_kind")
    op.execute("ALTER TABLE wastage_params DROP COLUMN source")
    op.execute("ALTER TABLE wastage_params DROP COLUMN sigma_logit")
