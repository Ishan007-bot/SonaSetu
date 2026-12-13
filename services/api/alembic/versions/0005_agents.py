"""Order Agent, Tool API and Control Room (build.md 7.2, 7.5; M7).

- agent_runs gets shop_id (the Control Room stream is per shop), status and finished_at (a run is shown
  while it is still calling tools).
- agent_steps gets mode (which brain chose the call: live / fallback / replay) and ok.
- messages: what an agent queued for a karigar or jeweller (the simulator delivers them in M8).
- proposals: reassignment and other "propose only" actions the jeweller accepts or declines.
- handoffs: tickets for the JanAI Cafe operator.
No table here can approve, pay or change the ledger: that gate is kept by absence (build.md 7.2).

Revision ID: 0005
Revises: 0004
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE agent_runs ADD COLUMN shop_id UUID REFERENCES shops(id)")
    op.execute("ALTER TABLE agent_runs ADD COLUMN status TEXT DEFAULT 'done'")
    op.execute("ALTER TABLE agent_runs ADD COLUMN finished_at TIMESTAMPTZ")
    op.execute("CREATE INDEX agent_runs_shop_started ON agent_runs (shop_id, started_at DESC)")
    op.execute("ALTER TABLE agent_steps ADD COLUMN mode TEXT")
    op.execute("ALTER TABLE agent_steps ADD COLUMN ok BOOLEAN")
    op.execute("CREATE INDEX agent_steps_run ON agent_steps (run_id, id)")
    op.execute("""
    CREATE TABLE messages (
      id UUID PRIMARY KEY, shop_id UUID REFERENCES shops(id), order_id UUID REFERENCES orders(id),
      karigar_id UUID REFERENCES karigars(id), run_id UUID REFERENCES agent_runs(id),
      to_party TEXT CHECK (to_party IN ('karigar','jeweller')), channel TEXT DEFAULT 'sim',
      language TEXT, template TEXT, text TEXT, voice BOOLEAN DEFAULT true,
      status TEXT DEFAULT 'queued', created_at TIMESTAMPTZ DEFAULT now()
    )""")
    op.execute("CREATE INDEX messages_order ON messages (order_id, created_at)")
    op.execute("""
    CREATE TABLE proposals (
      id UUID PRIMARY KEY, shop_id UUID REFERENCES shops(id), order_id UUID REFERENCES orders(id),
      run_id UUID REFERENCES agent_runs(id), kind TEXT, payload JSONB, reason TEXT,
      status TEXT DEFAULT 'pending' CHECK (status IN ('pending','accepted','declined')),
      created_at TIMESTAMPTZ DEFAULT now(), decided_at TIMESTAMPTZ
    )""")
    op.execute("""
    CREATE TABLE handoffs (
      id UUID PRIMARY KEY, shop_id UUID REFERENCES shops(id), order_id UUID REFERENCES orders(id),
      run_id UUID REFERENCES agent_runs(id), reason TEXT,
      status TEXT DEFAULT 'open' CHECK (status IN ('open','closed')), created_at TIMESTAMPTZ DEFAULT now()
    )""")
    op.execute("ALTER TABLE followups ADD COLUMN run_id UUID REFERENCES agent_runs(id)")
    op.execute("ALTER TABLE followups ADD COLUMN created_at TIMESTAMPTZ DEFAULT now()")


def downgrade() -> None:
    op.execute("ALTER TABLE followups DROP COLUMN created_at")
    op.execute("ALTER TABLE followups DROP COLUMN run_id")
    for t in ("handoffs", "proposals", "messages"):
        op.execute(f"DROP TABLE IF EXISTS {t}")
    op.execute("ALTER TABLE agent_steps DROP COLUMN ok")
    op.execute("ALTER TABLE agent_steps DROP COLUMN mode")
    op.execute("ALTER TABLE agent_runs DROP COLUMN finished_at")
    op.execute("ALTER TABLE agent_runs DROP COLUMN status")
    op.execute("ALTER TABLE agent_runs DROP COLUMN shop_id")
