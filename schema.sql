CREATE TABLE IF NOT EXISTS items (
    id          BIGSERIAL PRIMARY KEY,
    source      TEXT NOT NULL,
    url         TEXT NOT NULL UNIQUE,
    title       TEXT,
    body        TEXT,
    posted_at   TIMESTAMPTZ,
    fetched_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_pain     BOOLEAN,
    field       TEXT,
    summary     TEXT,
    score       SMALLINT,
    demand      SMALLINT,
    target_audience TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS items_pain_score ON items (is_pain, score DESC);

CREATE TABLE IF NOT EXISTS report_history (
    id             BIGSERIAL PRIMARY KEY,
    report_id      BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    action         TEXT NOT NULL,
    problem        TEXT NOT NULL,
    occurred_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    model          TEXT,
    input_tokens   INT,
    output_tokens  INT,
    cost_usd       NUMERIC(10, 6)
);

CREATE TABLE IF NOT EXISTS reports (
    id              BIGSERIAL PRIMARY KEY,
    problem         TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ,
    section_summary             TEXT,
    section_solution            TEXT,
    section_arch_technical      TEXT,
    section_arch_nontechnical   TEXT,
    section_market_demand       TEXT,
    section_sales_strategy      TEXT,
    section_revenue_model       TEXT,
    section_timeline            TEXT,
    section_learning            TEXT,
    section_impact              TEXT
);
