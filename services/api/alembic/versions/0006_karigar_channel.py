"""Karigar channel: the simulator and (later) WhatsApp share one message thread (build.md 9; M8).

messages gets the inbound side: direction (out = to the party, in = from the karigar), the audio and transcript of a
voice note, which engine heard it, a meta field for what an outbound message is waiting for (a weight confirmation,
a dispute read-back) and delivered_at (set when the karigar's phone has shown it).
confirmations get the message they came from and the karigar.

Revision ID: 0006
Revises: 0005
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE messages ADD COLUMN direction TEXT DEFAULT 'out' CHECK (direction IN ('out','in'))")
    op.execute("ALTER TABLE messages ADD COLUMN audio_path TEXT")
    op.execute("ALTER TABLE messages ADD COLUMN transcript TEXT")
    op.execute("ALTER TABLE messages ADD COLUMN heard_by TEXT")
    op.execute("ALTER TABLE messages ADD COLUMN meta JSONB")
    op.execute("ALTER TABLE messages ADD COLUMN delivered_at TIMESTAMPTZ")
    op.execute("CREATE INDEX messages_karigar ON messages (karigar_id, created_at)")
    op.execute("ALTER TABLE confirmations ADD COLUMN message_id UUID REFERENCES messages(id)")
    op.execute("ALTER TABLE confirmations ADD COLUMN karigar_id UUID REFERENCES karigars(id)")
    op.execute("CREATE INDEX confirmations_entry ON confirmations (ledger_entry_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS confirmations_entry")
    op.execute("ALTER TABLE confirmations DROP COLUMN karigar_id")
    op.execute("ALTER TABLE confirmations DROP COLUMN message_id")
    op.execute("DROP INDEX IF EXISTS messages_karigar")
    for c in ("delivered_at", "meta", "heard_by", "transcript", "audio_path", "direction"):
        op.execute(f"ALTER TABLE messages DROP COLUMN {c}")
