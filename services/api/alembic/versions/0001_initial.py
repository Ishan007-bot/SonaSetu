"""Initial schema (build.md section 4).

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = """
CREATE TABLE shops (
  id UUID PRIMARY KEY, name TEXT NOT NULL, gstin TEXT, address TEXT, state_code TEXT,
  language TEXT DEFAULT 'kn', created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE users (
  id UUID PRIMARY KEY, shop_id UUID REFERENCES shops, role TEXT CHECK (role IN
  ('jeweller','munim','karigar','refiner','cafe','admin')), name TEXT, phone TEXT UNIQUE,
  language TEXT DEFAULT 'hi'
);
CREATE TABLE karigars (
  id UUID PRIMARY KEY, user_id UUID REFERENCES users, workshop_address TEXT,
  gstin TEXT, skills TEXT[], languages TEXT[]
);
CREATE TABLE terms (
  id UUID PRIMARY KEY, shop_id UUID REFERENCES shops, karigar_id UUID REFERENCES karigars,
  process TEXT, wastage_allowance_ppt INT,
  labour_rate_paise_per_g INT, labour_rate_paise_per_piece INT,
  sweepings_owner TEXT CHECK (sweepings_owner IN ('karigar','jeweller','split')),
  sweepings_split_karigar_pct INT, agreed_at TIMESTAMPTZ, agreed_voice_id UUID,
  UNIQUE (shop_id, karigar_id, process)
);
CREATE TABLE orders (
  id UUID PRIMARY KEY, code TEXT UNIQUE,
  shop_id UUID REFERENCES shops, karigar_id UUID REFERENCES karigars,
  process TEXT, design TEXT, pieces INT, occasion_date DATE, due_date DATE,
  status TEXT CHECK (status IN ('draft','issued','in_progress','returned',
         'reconciled','settled','disputed','cancelled')),
  qr_token TEXT UNIQUE, created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE photos (
  id UUID PRIMARY KEY, sha256 TEXT, phash BIGINT, device_id TEXT, captured_at TIMESTAMPTZ,
  qr_token_seen TEXT, reader_a TEXT, reader_b TEXT, agreed BOOLEAN,
  final_reading_mg INT, manual_override BOOLEAN DEFAULT false, flags TEXT[],
  path TEXT
);
CREATE TABLE ledger_entries (
  id BIGSERIAL PRIMARY KEY, shop_id UUID REFERENCES shops, seq INT NOT NULL,
  order_id UUID REFERENCES orders, kind TEXT CHECK (kind IN
    ('ISSUE','RETURN_PIECE','RETURN_SCRAP','RECOVERY_ALLOC','ADJUSTMENT')),
  gross_mg INT NOT NULL, purity_ppt INT NOT NULL, fine_mg INT NOT NULL,
  purity_status TEXT CHECK (purity_status IN ('declared','verified')),
  photo_id UUID REFERENCES photos, ref_id UUID,
  client_created_at TIMESTAMPTZ, created_at TIMESTAMPTZ DEFAULT now(),
  prev_hash CHAR(64) NOT NULL, hash CHAR(64) NOT NULL,
  UNIQUE (shop_id, seq)
);
CREATE RULE no_update AS ON UPDATE TO ledger_entries DO INSTEAD NOTHING;
CREATE RULE no_delete AS ON DELETE TO ledger_entries DO INSTEAD NOTHING;

CREATE TABLE confirmations (
  id UUID PRIMARY KEY, ledger_entry_id BIGINT REFERENCES ledger_entries, party TEXT,
  channel TEXT, audio_path TEXT, transcript TEXT, language TEXT, intent JSONB,
  status TEXT CHECK (status IN ('pending','confirmed','disputed')), at TIMESTAMPTZ
);
CREATE TABLE refiner_lots (
  id UUID PRIMARY KEY, karigar_id UUID REFERENCES karigars, refiner_name TEXT,
  lot_no TEXT, period_start DATE, period_end DATE, dust_gross_mg INT,
  recovered_fine_mg INT, slip_photo_id UUID REFERENCES photos,
  declared_off_platform_fine_mg INT DEFAULT 0, fields JSONB, confirmed BOOLEAN
);
CREATE TABLE allocations (
  id UUID PRIMARY KEY, lot_id UUID REFERENCES refiner_lots, order_id UUID NULL,
  fine_mg INT, unattributed BOOLEAN DEFAULT false
);
CREATE TABLE wastage_params (
  karigar_id UUID, process TEXT, mu_logit REAL, var_logit REAL, n INT,
  p05_ppt INT, p50_ppt INT, p95_ppt INT, fitted_at TIMESTAMPTZ,
  PRIMARY KEY (karigar_id, process)
);
CREATE TABLE challans (
  id UUID PRIMARY KEY, shop_id UUID, order_id UUID, number TEXT UNIQUE, date DATE,
  direction TEXT CHECK (direction IN ('out','back')), hsn TEXT, description TEXT,
  qty_g NUMERIC(10,3), value_paise BIGINT, pdf_path TEXT, payload JSONB
);
CREATE TABLE settlements (
  id UUID PRIMARY KEY, order_id UUID, lines JSONB, total_paise BIGINT,
  status TEXT CHECK (status IN ('draft','pending_approval','approved','paid','rejected')),
  upi_ref TEXT, drafted_by TEXT, created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE approvals (
  id UUID PRIMARY KEY, subject_type TEXT, subject_id UUID, party TEXT,
  decision TEXT, channel TEXT, evidence JSONB, at TIMESTAMPTZ
);
CREATE TABLE agent_runs (
  id UUID PRIMARY KEY, agent TEXT, trigger TEXT, order_id UUID, lyzr_session_id TEXT,
  input JSONB, output JSONB, mode TEXT CHECK (mode IN ('live','fallback','replay')),
  latency_ms INT, ok BOOLEAN, started_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE agent_steps (
  id BIGSERIAL PRIMARY KEY, run_id UUID REFERENCES agent_runs, tool TEXT, args JSONB,
  result JSONB, at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE followups (
  id UUID PRIMARY KEY, order_id UUID, due_at TIMESTAMPTZ, purpose TEXT, done BOOLEAN DEFAULT false
);
CREATE TABLE passport_consents (karigar_id UUID PRIMARY KEY, share_wastage BOOLEAN,
  share_ontime BOOLEAN, share_volume BOOLEAN, updated_at TIMESTAMPTZ);
CREATE TABLE passport_shares (token TEXT PRIMARY KEY, karigar_id UUID, audience TEXT,
  expires_at TIMESTAMPTZ, payload JSONB, signature TEXT);
"""

TABLES = [
    "passport_shares", "passport_consents", "followups", "agent_steps", "agent_runs",
    "approvals", "settlements", "challans", "wastage_params", "allocations", "refiner_lots",
    "confirmations", "ledger_entries", "photos", "orders", "terms", "karigars", "users", "shops",
]


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
