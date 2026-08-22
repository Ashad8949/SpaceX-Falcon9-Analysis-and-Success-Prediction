.PHONY: ingest transform train predict all test lint format schema

# One-time: create raw/analytics/ml schemas in the warehouse.
schema:    ; python -m src.ingest.db --init

ingest:    ; python -m src.ingest.load_launches && python -m src.ingest.load_wikipedia
# `dbt build` runs the snapshot in DAG order (after dim_booster), so it works on
# a cold start where a standalone `dbt snapshot` would fail.
transform: ; cd dbt && dbt deps && dbt build
train:     ; python -m src.ml.train
predict:   ; python -m src.ml.predict && python -m src.ml.evaluate
all: schema ingest transform train predict

test:      ; pytest -q && cd dbt && dbt parse
lint:      ; ruff check . && ruff format --check .
format:    ; ruff format . && ruff check --fix .
