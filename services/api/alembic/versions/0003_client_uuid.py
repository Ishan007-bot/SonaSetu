"""Idempotency key for offline writes (build.md section 8: "Idempotency key = client UUID").

The phone gives every write a UUID before it goes into the outbox. A retried sync carries the
same UUID, so the server appends the entry once. Like `synthetic`, it is outside the hash.

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ledger_entries ADD COLUMN client_uuid UUID UNIQUE")


def downgrade() -> None:
    op.execute("ALTER TABLE ledger_entries DROP COLUMN client_uuid")
