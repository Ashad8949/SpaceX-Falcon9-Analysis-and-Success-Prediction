-- Warehouse bootstrap. Run once (make schema).
CREATE SCHEMA IF NOT EXISTS raw;        -- untransformed API payloads
CREATE SCHEMA IF NOT EXISTS analytics;  -- dbt output (staging/intermediate/marts land in sub-schemas)
CREATE SCHEMA IF NOT EXISTS ml;         -- predictions, metrics, prediction log

-- Raw launch payloads. The full JSON is kept so a parser bug never requires
-- re-hitting the rate-limited API — we reparse from raw.
CREATE TABLE IF NOT EXISTS raw.launches (
    launch_id     text PRIMARY KEY,        -- LL2 uuid
    net           timestamptz,             -- No Earlier Than
    status_id     int,
    rocket_config text,
    payload       jsonb NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_raw_launches_net ON raw.launches (net);

-- NET (No Earlier Than) history: one row per distinct NET value we have ever
-- observed for a launch. Because we snapshot on every run, the sequence of NETs
-- lets us measure schedule slip — how far a launch moved from first announcement
-- to liftoff (guide §0.4). first_observed_at is set once; last_observed_at moves.
CREATE TABLE IF NOT EXISTS raw.launch_net_history (
    launch_id         text NOT NULL,
    net               timestamptz NOT NULL,
    status_id         int,
    first_observed_at timestamptz NOT NULL DEFAULT now(),
    last_observed_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (launch_id, net)
);
CREATE INDEX IF NOT EXISTS ix_net_history_launch ON raw.launch_net_history (launch_id);

-- Wikipedia payload-mass backfill (LL2 mass is incomplete pre-2015).
CREATE TABLE IF NOT EXISTS raw.wikipedia_payload_mass (
    flight_no       int,
    launch_date     date,
    payload_name    text,
    payload_mass_kg numeric,
    orbit           text,
    source_url      text,
    ingested_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (flight_no, payload_name)
);

-- ML prediction log: predict upcoming launches, grade once they land.
CREATE TABLE IF NOT EXISTS ml.prediction_log (
    prediction_id     bigserial PRIMARY KEY,
    launch_id         text NOT NULL,
    predicted_at      timestamptz NOT NULL DEFAULT now(),
    model_version     text NOT NULL,
    scheduled_net     timestamptz,
    p_landing_success numeric NOT NULL,
    actual_outcome    boolean,          -- NULL until the launch completes
    scored_at         timestamptz,
    UNIQUE (launch_id, model_version, predicted_at)
);

-- Persisted SHAP feature importance, one row per feature per training run.
CREATE TABLE IF NOT EXISTS ml.feature_importance (
    model_version   text NOT NULL,
    trained_at      timestamptz NOT NULL,
    feature         text NOT NULL,
    mean_abs_shap   numeric NOT NULL,
    PRIMARY KEY (model_version, trained_at, feature)
);
