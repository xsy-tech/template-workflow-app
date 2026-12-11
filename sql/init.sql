BEGIN;

CREATE TABLE IF NOT EXISTS reorder_sessions (
    id TEXT PRIMARY KEY,
    seeded_for DATE
);

CREATE TABLE IF NOT EXISTS reorder_proposals (
    session_id TEXT NOT NULL REFERENCES reorder_sessions (id) ON DELETE CASCADE,
    id TEXT NOT NULL, generation TEXT NOT NULL, created_at TEXT, sku TEXT, product TEXT,
    category TEXT, location TEXT, supplier TEXT, new_supplier INTEGER,
    on_hand INTEGER, on_order INTEGER, weekly_forecast DOUBLE PRECISION,
    lead_time_days INTEGER, case_pack INTEGER, unit_cost DOUBLE PRECISION,
    proposed_qty INTEGER, confidence DOUBLE PRECISION, priority TEXT,
    demand_spike INTEGER, cutoff TEXT, reasoning TEXT, history TEXT,
    forecast TEXT, status TEXT, final_qty INTEGER, decided_by TEXT,
    decided_at TEXT, note TEXT, PRIMARY KEY (session_id, id)
);

CREATE TABLE IF NOT EXISTS reorder_decisions (
    session_id TEXT NOT NULL REFERENCES reorder_sessions (id) ON DELETE CASCADE,
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, proposal_id TEXT,
    decided_at TEXT, reviewer TEXT, action TEXT, product TEXT,
    category TEXT, location TEXT, agent_qty INTEGER, final_qty INTEGER,
    value DOUBLE PRECISION, note TEXT
);

CREATE TABLE IF NOT EXISTS reorder_policies (
    session_id TEXT NOT NULL REFERENCES reorder_sessions (id) ON DELETE CASCADE,
    category TEXT NOT NULL, auto_approve_limit DOUBLE PRECISION,
    order_cap DOUBLE PRECISION, max_change_pct DOUBLE PRECISION, min_confidence DOUBLE PRECISION,
    updated_by TEXT, updated_at TEXT, PRIMARY KEY (session_id, category)
);

CREATE INDEX IF NOT EXISTS reorder_decisions_session_date
    ON reorder_decisions (session_id, decided_at DESC);

COMMIT;
