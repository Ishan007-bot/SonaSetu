"""Challans per shop (build.md 5.6).

- Numbers restart each financial year per shop (DC/26-27/00001), so two shops can both have
  DC/26-27/00001: uniqueness becomes (shop_id, number) instead of number alone.
- Each challan points at the ledger entry that caused it; one challan per entry.
- Karigars get a state code: an unregistered job worker is identified by state on ITC-04, and it
  decides whether the movement is inter-state (place of supply on the challan).

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE challans DROP CONSTRAINT IF EXISTS challans_number_key")
    op.execute("ALTER TABLE challans ADD CONSTRAINT challans_shop_number_key UNIQUE (shop_id, number)")
    op.execute("ALTER TABLE challans ADD COLUMN ledger_entry_id BIGINT UNIQUE REFERENCES ledger_entries(id)")
    op.execute("ALTER TABLE challans ADD COLUMN created_at TIMESTAMPTZ DEFAULT now()")
    op.execute("CREATE INDEX challans_shop_date ON challans (shop_id, date)")
    op.execute("ALTER TABLE karigars ADD COLUMN state_code TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE karigars DROP COLUMN state_code")
    op.execute("DROP INDEX challans_shop_date")
    op.execute("ALTER TABLE challans DROP COLUMN created_at")
    op.execute("ALTER TABLE challans DROP COLUMN ledger_entry_id")
    op.execute("ALTER TABLE challans DROP CONSTRAINT challans_shop_number_key")
    op.execute("ALTER TABLE challans ADD CONSTRAINT challans_number_key UNIQUE (number)")
