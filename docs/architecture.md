# Architecture

```
                          ┌──────────────────────────┐
                          │ Launch Library 2 (ll.the- │
                          │ spacedevs.com) + Wikipedia │
                          └────────────┬──────────────┘
                                       │  src/ingest (idempotent upsert,
                                       │  rate-limit aware, JSONB cache)
                                       ▼
                          ┌──────────────────────────┐
                          │  Postgres · schema: raw   │
                          └────────────┬──────────────┘
                                       │  dbt (snapshot → build)
                                       ▼
             ┌───────────────────────────────────────────────┐
             │  Postgres · analytics_{staging,intermediate,   │
             │  marts}  +  snapshots (SCD2 booster history)   │
             └───────────┬───────────────────────┬───────────┘
                         │                        │
          src/ml (chronological CV,      app/streamlit_app.py
          calibrated, SHAP) → schema ml  Power BI (docs/powerbi)
                         │
                         ▼
             ml.prediction_log (self-scoring), ml.feature_importance
```

Orchestrated by **GitHub Actions**, weekly (Mondays 06:00 UTC). CI runs ruff +
pytest + `dbt parse` on every PR.

**Deliberately NOT used:** Kafka, Spark, Airflow, Kubernetes. A few-thousand-row
dataset does not warrant them; GitHub Actions + Postgres + dbt is the right size.
Graduate to Dagster only past ~10 pipeline steps or when asset-level lineage and
backfills are needed.

> Replace this ASCII sketch with a rendered `architecture.png` for the README
> header once the diagram is finalized.
