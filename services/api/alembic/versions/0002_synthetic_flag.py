"""Mark seeded demo rows (build.md section 10: every seeded row has synthetic=true).

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ["shops", "users", "karigars", "terms", "orders", "ledger_entries"]


def upgrade() -> None:
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ADD COLUMN synthetic BOOLEAN NOT NULL DEFAULT false")


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} DROP COLUMN synthetic")
