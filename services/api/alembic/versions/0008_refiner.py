"""Refiner lots and allocations (build.md 5.4 and 6.3; M10).

refiner_lots gains what the slip says beyond build.md's columns (slip_date, fineness_ppt), when it was confirmed,
a client_uuid so a double tap confirms once, and a unique (refiner, lot number) so a slip cannot be used twice.
allocations gains the shop (the lot spans jewellers), the RECOVERY_ALLOC ledger entry it wrote, and the numbers that
decided it (weight, cap, and the order's unexplained loss before), so the split can be audited later.

Revision ID: 0008
Revises: 0007
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
      ALTER TABLE refiner_lots
        ADD COLUMN slip_date DATE,
        ADD COLUMN fineness_ppt REAL,
        ADD COLUMN created_at TIMESTAMPTZ DEFAULT now(),
        ADD COLUMN client_uuid UUID UNIQUE,
        ADD COLUMN synthetic BOOLEAN NOT NULL DEFAULT false""")
    op.execute("CREATE UNIQUE INDEX refiner_lot_no ON refiner_lots (lower(refiner_name), upper(lot_no))")
    op.execute("""
      ALTER TABLE allocations
        ADD COLUMN shop_id UUID REFERENCES shops,
        ADD COLUMN ledger_entry_id BIGINT REFERENCES ledger_entries,
        ADD COLUMN weight BIGINT,
        ADD COLUMN cap_mg INT,
        ADD COLUMN unexplained_before_mg INT""")
    op.execute("CREATE INDEX allocations_lot ON allocations (lot_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS allocations_lot")
    op.execute("""ALTER TABLE allocations DROP COLUMN unexplained_before_mg, DROP COLUMN cap_mg, DROP COLUMN weight,
                  DROP COLUMN ledger_entry_id, DROP COLUMN shop_id""")
    op.execute("DROP INDEX IF EXISTS refiner_lot_no")
    op.execute("""ALTER TABLE refiner_lots DROP COLUMN synthetic, DROP COLUMN client_uuid, DROP COLUMN created_at,
                  DROP COLUMN fineness_ppt, DROP COLUMN slip_date""")
