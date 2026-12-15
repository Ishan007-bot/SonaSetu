"""Karigar UPI id for real UPI payment links (M15).

Revision ID: 0010
Revises: 0009
"""
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE karigars ADD COLUMN IF NOT EXISTS upi_id TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE karigars DROP COLUMN IF EXISTS upi_id")
