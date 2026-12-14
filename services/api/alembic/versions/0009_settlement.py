"""Settlements and approvals (build.md 5.8; M11).

settlements gains the shop, the Settlement Agent's reasons and its spoken summary for the karigar, the agent run,
and when it was paid; one live settlement per order (a rejected one can be redrafted). approvals: one decision per
party per subject.

Revision ID: 0009
Revises: 0008
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
      ALTER TABLE settlements ADD COLUMN IF NOT EXISTS shop_id UUID REFERENCES shops;
      ALTER TABLE settlements ADD COLUMN IF NOT EXISTS reasons JSONB;
      ALTER TABLE settlements ADD COLUMN IF NOT EXISTS karigar_summary TEXT;
      ALTER TABLE settlements ADD COLUMN IF NOT EXISTS run_id UUID;
      ALTER TABLE settlements ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ;
      CREATE UNIQUE INDEX IF NOT EXISTS settlements_one_live ON settlements (order_id) WHERE status <> 'rejected';
      CREATE UNIQUE INDEX IF NOT EXISTS approvals_one_per_party ON approvals (subject_type, subject_id, party);
    """)


def downgrade() -> None:
    op.execute("""
      DROP INDEX IF EXISTS approvals_one_per_party;
      DROP INDEX IF EXISTS settlements_one_live;
      ALTER TABLE settlements DROP COLUMN IF EXISTS paid_at, DROP COLUMN IF EXISTS run_id,
        DROP COLUMN IF EXISTS karigar_summary, DROP COLUMN IF EXISTS reasons, DROP COLUMN IF EXISTS shop_id;
    """)
