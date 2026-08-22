# SpaceX Falcon 9 — End-to-End Analytics Platform
### Implementation Guide

Rebuilding `SpaceX-Falcon9-Analysis-and-Success-Prediction` from a notebook collection into a scheduled, tested, documented analytics platform.

---

## Part 0 — Additional suggestions (beyond ingestion → dbt → dashboard)

Five things that cost little and separate this from every other capstone repo.

### 0.1 A self-scoring prediction log ⭐ highest impact

Because the pipeline runs weekly, it can predict **launches that haven't happened yet**, store those predictions, and grade itself once the outcome lands.

```
Week 1: predict Starlink G-12-5 landing → P(success) = 0.987 → write to pred_log
Week 3: launch occurs, outcome ingested → pred_log row scored
Week 8: dashboard shows rolling Brier score + calibration curve over 40 real predictions
```

Almost no portfolio project can show *out-of-sample performance on genuinely unseen future events*. It converts your ML section from "I ran train_test_split" into "here is my model's live track record." Build this even if you skip everything else in Part 0.

### 0.2 SCD Type 2 on boosters

Boosters change state over time — Block 4 → Block 5 upgrades, active → expended → lost. A flat dimension throws that history away. `dbt snapshot` gives you Type 2 history for free and lets you answer "what was this booster's flight count *at the time of* that launch" without leakage. This is core analytics-engineering vocabulary and very few juniors demonstrate it.

### 0.3 Widen the lens to the global launch market

Launch Library 2 covers *all* orbital launches, not just SpaceX. Ingest everything and keep Falcon 9 as the focal point. You unlock benchmarking questions a SpaceX-only dataset can't touch:

- SpaceX's share of global orbital mass to LEO by quarter
- Falcon 9 cadence vs. every other provider combined
- Reuse rate as an industry trend line, not a single-company stat

Same pipeline, roughly 5× the analytical surface area.

### 0.4 Scrub and delay analytics

LL2 exposes `holdreason`, `failreason`, `probability` (weather go/no-go %), and `net` (No Earlier Than) timestamps that change as a launch slips. Snapshot `net` weekly and you can measure **schedule slip** — how far launches move from first announcement to liftoff, by pad, by customer, by season. This is a genuinely under-explored angle and it's operational analytics, not just ML.

### 0.5 Publish a writeup

A blog post or LinkedIn article walking through one non-obvious finding, with your architecture diagram, is often what actually gets a recruiter to open the repo. The repo is the evidence; the writeup is the pitch.

---

## Part 1 — Define the questions first

Everything downstream serves these. Put them at the top of your README.

**Theme: booster reusability economics.**

| # | Question | Type | Where it's answered |
|---|---|---|---|
| Q1 | How has booster turnaround time (days between flights) trended? | Descriptive | `mart_booster_flight` |
| Q2 | How many flights does a booster achieve before retirement, by block? | Descriptive | `mart_booster` + snapshot |
| Q3 | Which factors predict a landing failure? | Diagnostic | ML + SHAP |
| Q4 | What's the probability of success for upcoming launches? | Predictive | `pred_log` |
| Q5 | How has implied cost-per-kg to LEO moved as reuse increased? | Modeled estimate | `metrics_launch_economics` |

> ⚠️ On Q5: SpaceX doesn't publish internal costs. You are building an **estimate from published list prices and analyst assumptions**, and you must label it as such in the dashboard and the README. Presenting a modeled number as fact is the single fastest way to lose credibility with a technical reviewer. State your assumptions in a visible `assumptions.yml` and let the dashboard read from it.

---

## Part 2 — Target repository structure

```
spacex-analytics/
├── .github/workflows/
│   ├── pipeline.yml            # weekly: ingest → dbt → train → predict
│   └── ci.yml                  # on PR: lint, pytest, dbt parse
├── src/
│   ├── ingest/
│   │   ├── ll2_client.py       # API client, retry, rate-limit aware
│   │   ├── load_launches.py    # → raw.launches
│   │   ├── load_wikipedia.py   # payload mass backfill
│   │   └── db.py               # engine, upsert helper
│   ├── ml/
│   │   ├── features.py         # reads mart, builds X/y
│   │   ├── train.py            # chronological CV, artifact + metrics
│   │   ├── predict.py          # scores upcoming → pred_log
│   │   └── evaluate.py         # scores matured pred_log rows
│   └── config.py               # pydantic settings from env
├── dbt/
│   ├── models/
│   │   ├── staging/            # stg_ll2__launches.sql, ...
│   │   ├── intermediate/       # int_booster_flights.sql, ...
│   │   └── marts/              # fct_, dim_, metrics_
│   ├── snapshots/              # booster_status_snapshot.sql
│   ├── tests/                  # singular tests
│   ├── macros/
│   ├── dbt_project.yml
│   └── packages.yml            # dbt_utils, dbt_expectations
├── app/
│   ├── streamlit_app.py
│   └── powerbi/spacex.pbix
├── notebooks/                  # exploratory ONLY, numbered, no pipeline logic
├── tests/                      # pytest for src/
├── docs/
│   ├── architecture.png
│   └── data_dictionary.md
├── assumptions.yml
├── pyproject.toml
├── Makefile
├── .env.example
└── README.md
```

**Rule:** if a notebook produces something the pipeline needs, that logic belongs in `src/`. Notebooks are for narrative and exploration only. This one discipline is what makes the repo read as engineering rather than coursework.

---

## Part 3 — Phase 0: Environment (½ day)

### 3.1 Warehouse

Create a free Postgres on **Neon** (`neon.tech`) or **Supabase**. Neon's free tier is generous and gives you a connection string immediately. Create three schemas:

```sql
CREATE SCHEMA raw;        -- untransformed API payloads
CREATE SCHEMA analytics;  -- dbt output
CREATE SCHEMA ml;         -- predictions, metrics, prediction log
```

### 3.2 Local setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # fill in DATABASE_URL
```

`pyproject.toml` dependencies:

```toml
[project]
name = "spacex-analytics"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "requests>=2.32",
  "sqlalchemy>=2.0",
  "psycopg[binary]>=3.2",
  "pandas>=2.2",
  "pydantic-settings>=2.4",
  "tenacity>=9.0",
  "beautifulsoup4>=4.12",
  "lxml>=5.3",
  "scikit-learn>=1.5",
  "lightgbm>=4.5",
  "shap>=0.46",
  "joblib>=1.4",
  "streamlit>=1.38",
  "plotly>=5.24",
]

[project.optional-dependencies]
dev = ["dbt-core>=1.8", "dbt-postgres>=1.8", "pytest>=8.3", "ruff>=0.6", "pre-commit>=3.8"]
```

Pin versions. An unpinned `requirements.txt` is the reason the current repo probably won't install.

### 3.3 Makefile

```makefile
.PHONY: ingest transform train predict all test lint

ingest:    ; python -m src.ingest.load_launches && python -m src.ingest.load_wikipedia
transform: ; cd dbt && dbt snapshot && dbt build
train:     ; python -m src.ml.train
predict:   ; python -m src.ml.predict && python -m src.ml.evaluate
all: ingest transform train predict
test:      ; pytest -q && cd dbt && dbt parse
lint:      ; ruff check . && ruff format --check .
```

`make all` reproducing the entire project from an empty database is the deliverable that matters most.

---

## Part 4 — Phase 1: Ingestion (1 weekend)

### 4.1 Source of truth

The old `api.spacexdata.com` is archived and returns TLS errors — it was only ever an aggregator over Launch Library 2 anyway. Go to the source:

- **Primary:** `https://ll.thespacedevs.com/2.2.0/launch/` — launches, boosters, landings, pads
- **Backfill:** Wikipedia *List of Falcon 9 and Falcon Heavy launches* — payload mass where LL2 is null
- **Dev endpoint:** `https://lldev.thespacedevs.com/2.2.0/launch/` — cached copy, effectively unlimited, **use this while developing**

> Rate limits on the free anonymous tier are tight (on the order of ~15 requests/hour). Design for it: develop against `lldev`, run production against `ll` with `mode=detailed&limit=100` pagination, cache raw JSON to disk, and never re-fetch a launch whose outcome is already final.

### 4.2 API client

```python
# src/ingest/ll2_client.py
import time, logging
from typing import Iterator
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

log = logging.getLogger(__name__)


class LL2Client:
    def __init__(self, base_url: str, page_size: int = 100, pause: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.page_size = page_size
        self.pause = pause
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "spacex-analytics/0.1 (github.com/<you>)"

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=4, min=4, max=120),
        retry=retry_if_exception_type(requests.RequestException),
    )
    def _get(self, url: str, params: dict | None = None) -> dict:
        r = self.session.get(url, params=params, timeout=45)
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", 3600))
            log.warning("Rate limited; sleeping %ss", wait)
            time.sleep(wait)
            r = self.session.get(url, params=params, timeout=45)
        r.raise_for_status()
        return r.json()

    def iter_launches(self, **filters) -> Iterator[dict]:
        """Yield launch objects, following pagination. mode=detailed is REQUIRED —
        the list serializer omits rocket.launcher_stage, which is where the
        landing and booster-reuse data lives."""
        params = {"limit": self.page_size, "mode": "detailed", "ordering": "net", **filters}
        url = f"{self.base_url}/launch/"
        while url:
            payload = self._get(url, params=params)
            yield from payload["results"]
            url, params = payload.get("next"), None  # `next` carries its own querystring
            if url:
                time.sleep(self.pause)
```

> **Verify field names against a live response before writing parsers.** Inspect one payload first — `python -c "import json,requests; print(json.dumps(requests.get('https://lldev.thespacedevs.com/2.2.0/launch/?limit=1&mode=detailed').json()['results'][0], indent=2))"`. The nested structure under `rocket.launcher_stage[]` is what you need; API shapes drift between minor versions.

### 4.3 Raw table

Store the whole payload as JSONB plus a few extracted keys. This means a parser bug never requires re-hitting a rate-limited API — you reparse from `raw`.

```sql
CREATE TABLE IF NOT EXISTS raw.launches (
    launch_id        text PRIMARY KEY,        -- LL2 uuid
    net              timestamptz,             -- No Earlier Than
    status_id        int,
    rocket_config    text,
    payload          jsonb NOT NULL,
    ingested_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_raw_launches_net ON raw.launches (net);
```

### 4.4 Idempotent upsert

Re-running must never duplicate rows. This is the property that makes scheduling safe.

```python
# src/ingest/db.py
from sqlalchemy import create_engine, text
from src.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)

UPSERT = text("""
INSERT INTO raw.launches (launch_id, net, status_id, rocket_config, payload, ingested_at)
VALUES (:launch_id, :net, :status_id, :rocket_config, CAST(:payload AS jsonb), now())
ON CONFLICT (launch_id) DO UPDATE SET
    net           = EXCLUDED.net,
    status_id     = EXCLUDED.status_id,
    rocket_config = EXCLUDED.rocket_config,
    payload       = EXCLUDED.payload,
    ingested_at   = now();
""")
```

```python
# src/ingest/load_launches.py
import json, logging
from src.ingest.ll2_client import LL2Client
from src.ingest.db import engine, UPSERT
from src.config import settings


def run() -> int:
    client = LL2Client(settings.ll2_base_url)
    n = 0
    with engine.begin() as conn:
        for launch in client.iter_launches(search="Falcon"):
            conn.execute(
                UPSERT,
                {
                    "launch_id": launch["id"],
                    "net": launch.get("net"),
                    "status_id": (launch.get("status") or {}).get("id"),
                    "rocket_config": ((launch.get("rocket") or {}).get("configuration") or {}).get(
                        "full_name"
                    ),
                    "payload": json.dumps(launch),
                },
            )
            n += 1
    logging.info("Upserted %d launches", n)
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
```

**Incremental mode for production:** pass `net__gte=<max(net) - 30 days>` so weekly runs fetch only the recent window plus anything that slipped. Full backfill runs once.

### 4.5 Tests

```python
# tests/test_ingest.py
def test_upsert_is_idempotent(pg_test_db):
    load_launches.run()
    first = count_rows("raw.launches")
    load_launches.run()
    assert count_rows("raw.launches") == first


def test_parse_handles_missing_launcher_stage(sample_payload_no_stage):
    # Early launches and some providers have no launcher_stage — must not KeyError
    assert parse_booster(sample_payload_no_stage) is None
```

---

## Part 5 — Phase 2: dbt modeling (1–2 weekends)

The most transferable skill in this whole project. Take your time here.

### 5.1 Project config

```yaml
# dbt/dbt_project.yml
name: spacex
version: "1.0.0"
profile: spacex
model-paths: ["models"]
snapshot-paths: ["snapshots"]

models:
  spacex:
    staging:      { +materialized: view,  +schema: staging }
    intermediate: { +materialized: view,  +schema: intermediate }
    marts:        { +materialized: table, +schema: marts }
```

```yaml
# dbt/packages.yml
packages:
  - package: dbt-labs/dbt_utils
    version: [">=1.3.0", "<2.0.0"]
  - package: calogica/dbt_expectations
    version: [">=0.10.0", "<0.11.0"]
```

### 5.2 Sources

```yaml
# dbt/models/staging/_sources.yml
version: 2
sources:
  - name: ll2
    schema: raw
    loaded_at_field: ingested_at
    freshness:
      warn_after:  { count: 8,  period: day }
      error_after: { count: 21, period: day }
    tables:
      - name: launches
        description: Raw Launch Library 2 launch payloads, one row per launch.
        columns:
          - name: launch_id
            tests: [unique, not_null]
```

Freshness checks mean a silently-broken scheduler shows up as a red build instead of a stale dashboard nobody notices.

### 5.3 Staging — unnest the JSON

```sql
-- dbt/models/staging/stg_ll2__launches.sql
with source as (select * from {{ source('ll2', 'launches') }}),

flattened as (
    select
        launch_id,
        payload ->> 'name'                                       as launch_name,
        (payload ->> 'net')::timestamptz                         as launched_at,
        payload -> 'status'  ->> 'abbrev'                        as launch_status,
        payload -> 'rocket'  -> 'configuration' ->> 'full_name'  as rocket_config,
        payload -> 'launch_service_provider' ->> 'name'          as provider_name,
        payload -> 'pad'     ->> 'name'                          as pad_name,
        payload -> 'pad'     -> 'location' ->> 'name'            as pad_location,
        (payload -> 'pad' ->> 'latitude')::numeric               as pad_latitude,
        (payload -> 'pad' ->> 'longitude')::numeric              as pad_longitude,
        payload -> 'mission' -> 'orbit' ->> 'abbrev'             as orbit_abbrev,
        payload -> 'mission' ->> 'type'                          as mission_type,
        (payload ->> 'probability')::int                         as weather_probability_pct,
        payload ->> 'holdreason'                                 as hold_reason,
        payload ->> 'failreason'                                 as fail_reason,
        payload -> 'rocket'  -> 'launcher_stage'                 as launcher_stages,
        ingested_at
    from source
)

select * from flattened
where rocket_config ilike '%Falcon%'   -- drop this line if you widen to global market (§0.3)
```

### 5.4 Intermediate — one row per booster per flight

This model is the reason a star schema beats the original flat CSV: turnaround analysis is impossible without it.

```sql
-- dbt/models/intermediate/int_booster_flights.sql
with launches as (select * from {{ ref('stg_ll2__launches') }}),

stages as (
    select
        l.launch_id,
        l.launched_at,
        stage ->> 'id'                                          as stage_id,
        stage -> 'launcher' ->> 'serial_number'                 as booster_serial,
        (stage -> 'launcher' ->> 'flight_proven')::boolean      as flight_proven,
        (stage ->> 'previous_flights')::int                     as previous_flights,
        (stage ->> 'turn_around_time_days')::int                as api_turnaround_days,
        (stage -> 'landing' ->> 'attempt')::boolean             as landing_attempted,
        (stage -> 'landing' ->> 'success')::boolean             as landing_success,
        stage -> 'landing' -> 'type'     ->> 'abbrev'           as landing_type,
        stage -> 'landing' -> 'location' ->> 'abbrev'           as landing_location
    from launches l,
         lateral jsonb_array_elements(coalesce(l.launcher_stages, '[]'::jsonb)) as stage
),

with_derived as (
    select
        *,
        row_number() over (partition by booster_serial order by launched_at)      as booster_flight_seq,
        lag(launched_at) over (partition by booster_serial order by launched_at)  as prev_flight_at
    from stages
    where booster_serial is not null
)

select
    *,
    extract(day from launched_at - prev_flight_at)::int as calc_turnaround_days
from with_derived
```

> Note the deliberate redundancy: `api_turnaround_days` (what LL2 says) vs. `calc_turnaround_days` (what you computed). Add a singular test asserting they agree within a tolerance. Catching a source-data disagreement and documenting it is exactly the kind of thing that reads as rigour.

### 5.5 Marts

```sql
-- dbt/models/marts/fct_launch.sql
{{ config(materialized='table') }}

select
    l.launch_id,
    l.launch_name,
    l.launched_at,
    l.launched_at::date                         as launch_date_key,
    {{ dbt_utils.generate_surrogate_key(['l.pad_name']) }}      as pad_key,
    {{ dbt_utils.generate_surrogate_key(['l.orbit_abbrev']) }}  as orbit_key,
    l.provider_name,
    l.rocket_config,
    l.launch_status,
    l.weather_probability_pct,
    l.fail_reason,
    b.booster_serial,
    b.booster_flight_seq,
    b.landing_attempted,
    b.landing_success,
    b.landing_type,
    b.calc_turnaround_days,
    case when l.launch_status in ('Success','Failure','Partial Failure') then true else false end as is_completed
from {{ ref('stg_ll2__launches') }} l
left join {{ ref('int_booster_flights') }} b using (launch_id)
```

Plus `dim_booster`, `dim_launchpad`, `dim_orbit`, `dim_date`, and a metrics layer:

```sql
-- dbt/models/marts/metrics_reusability_monthly.sql
select
    date_trunc('month', launched_at)                                    as month,
    count(*)                                                            as launches,
    count(*) filter (where booster_flight_seq > 1)                      as reflights,
    round(avg(calc_turnaround_days) filter (where booster_flight_seq > 1), 1) as avg_turnaround_days,
    round(100.0 * count(*) filter (where landing_success)
                / nullif(count(*) filter (where landing_attempted), 0), 2) as landing_success_pct
from {{ ref('fct_launch') }}
where is_completed
group by 1
order by 1
```

### 5.6 Tests — the credibility layer

```yaml
# dbt/models/marts/_marts.yml
version: 2
models:
  - name: fct_launch
    description: One row per launch. Grain — launch_id.
    columns:
      - name: launch_id
        tests: [unique, not_null]
      - name: launched_at
        tests:
          - not_null
          - dbt_expectations.expect_column_values_to_be_between:
              min_value: "'2006-01-01'::timestamptz"
              max_value: "now() + interval '2 years'"
      - name: landing_success
        tests:
          - accepted_values: { values: [true, false], quote: false }
      - name: booster_flight_seq
        tests:
          - dbt_expectations.expect_column_values_to_be_between:
              min_value: 1
              max_value: 50
```

```sql
-- dbt/tests/assert_no_landing_success_without_attempt.sql
select launch_id
from {{ ref('fct_launch') }}
where landing_success = true and landing_attempted = false
```

```sql
-- dbt/tests/assert_turnaround_sources_agree.sql
select launch_id, api_turnaround_days, calc_turnaround_days
from {{ ref('int_booster_flights') }}
where api_turnaround_days is not null
  and calc_turnaround_days is not null
  and abs(api_turnaround_days - calc_turnaround_days) > 2
```

### 5.7 Snapshot (SCD Type 2)

```sql
-- dbt/snapshots/booster_status_snapshot.sql
{% snapshot booster_status_snapshot %}
{{ config(
    target_schema='snapshots',
    unique_key='booster_serial',
    strategy='check',
    check_cols=['total_flights', 'status', 'block_version']
) }}
select booster_serial, total_flights, status, block_version
from {{ ref('dim_booster') }}
{% endsnapshot %}
```

Run `dbt snapshot` **before** `dbt build` so history is captured against the prior state.

### 5.8 Docs

```bash
cd dbt && dbt docs generate && dbt docs serve
```

Publish `dbt/target/` to GitHub Pages via Actions. A browsable lineage graph and data dictionary at a public URL is a strong signal — it shows you think about the people consuming your data, not just the code.

---

## Part 6 — Phase 3: Orchestration (1 day)

```yaml
# .github/workflows/pipeline.yml
name: weekly-pipeline
on:
  schedule:
    - cron: "0 6 * * 1"      # Mondays 06:00 UTC
  workflow_dispatch:          # keep this — lets you demo a run on demand

concurrency:
  group: pipeline
  cancel-in-progress: false

jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    env:
      DATABASE_URL: ${{ secrets.DATABASE_URL }}
      LL2_BASE_URL: https://ll.thespacedevs.com/2.2.0
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip
      - run: pip install -e ".[dev]"
      - name: Ingest
        run: python -m src.ingest.load_launches
      - name: Snapshot + transform
        working-directory: dbt
        run: dbt deps && dbt snapshot && dbt build --fail-fast
      - name: Retrain + predict + score
        run: |
          python -m src.ml.train
          python -m src.ml.predict
          python -m src.ml.evaluate
      - name: Upload dbt artifacts
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: dbt-target
          path: dbt/target/
```

Set `DATABASE_URL` under Settings → Secrets → Actions. **Never** commit a connection string; add a `gitleaks` pre-commit hook.

A visible history of green scheduled runs in your Actions tab is worth more than any badge — it proves the project is alive rather than a frozen snapshot from 2023.

**When to graduate to Dagster:** once you have >10 steps or want asset-level lineage and backfills. Not before. Actions is genuinely sufficient at this scale, and reaching for Airflow on a few-thousand-row dataset signals poor judgment rather than sophistication.

---

## Part 7 — Phase 4: Machine learning done honestly (1 weekend)

### 7.1 The three fixes that matter

| Capstone default | Problem | Fix |
|---|---|---|
| `train_test_split(shuffle=True)` | Leakage — 2020 rows predict 2016 rows | Chronological split / `TimeSeriesSplit` |
| `accuracy_score` | ~98% baseline from always predicting success | PR-AUC, recall on failures, Brier score |
| 18-row test set | 83.3% is just 15/18; models aren't really tied | Report CIs; use rolling-origin CV |

### 7.2 Features

```python
# src/ml/features.py
import pandas as pd
from src.ingest.db import engine

FEATURES = [
    "booster_flight_seq",  # reuse count at time of flight
    "days_since_prev_flight",
    "payload_mass_kg",
    "orbit_abbrev",
    "pad_name",
    "landing_type",  # ASDS vs RTLS — materially different difficulty
    "booster_block",
    "days_since_program_start",  # proxy for accumulated org experience
    "launches_last_90d",  # cadence pressure
]


def load_training_frame() -> pd.DataFrame:
    return pd.read_sql(
        """
        select *
        from analytics_marts.mart_launch_features
        where is_completed and landing_attempted
        order by launched_at
    """,
        engine,
        parse_dates=["launched_at"],
    )
```

**Leakage rules, non-negotiable:**
- Every feature must be knowable *before* liftoff. `fail_reason` is post-hoc — exclude it.
- `booster_flight_seq` must be the count *as of that flight*, not the booster's lifetime total. This is exactly what the SCD Type 2 snapshot protects you from getting wrong.
- Fit encoders and imputers **inside** the CV fold, via a `Pipeline`. Fitting on the full frame first leaks test distribution into training.

### 7.3 Training

```python
# src/ml/train.py
import json
from datetime import datetime
import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, brier_score_loss, recall_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from lightgbm import LGBMClassifier
from src.ml.features import load_training_frame, FEATURES

CAT = ["orbit_abbrev", "pad_name", "landing_type", "booster_block"]
NUM = [f for f in FEATURES if f not in CAT]


def build_pipeline() -> Pipeline:
    pre = ColumnTransformer(
        [
            (
                "num",
                Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]),
                NUM,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="most_frequent")),
                        ("oh", OneHotEncoder(handle_unknown="ignore", min_frequency=3)),
                    ]
                ),
                CAT,
            ),
        ]
    )
    clf = LGBMClassifier(
        n_estimators=400,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=10,
        class_weight="balanced",
        random_state=42,
    )
    return Pipeline([("pre", pre), ("clf", clf)])


def main() -> None:
    df = load_training_frame()
    X, y = df[FEATURES], df["landing_success"].astype(int)

    # Rolling-origin CV — every fold trains on the past, tests on the future.
    folds = []
    for tr, te in TimeSeriesSplit(n_splits=5).split(X):
        p = build_pipeline().fit(X.iloc[tr], y.iloc[tr])
        prob = p.predict_proba(X.iloc[te])[:, 1]
        folds.append(
            {
                "pr_auc": average_precision_score(y.iloc[te], prob),
                "brier": brier_score_loss(y.iloc[te], prob),
                "recall_failure": recall_score(
                    y.iloc[te], (prob > 0.5).astype(int), pos_label=0, zero_division=0
                ),
                "n_test": int(len(te)),
                "n_failures": int((y.iloc[te] == 0).sum()),
            }
        )

    metrics = {
        "folds": folds,
        "pr_auc_mean": float(np.mean([f["pr_auc"] for f in folds])),
        "pr_auc_std": float(np.std([f["pr_auc"] for f in folds])),
        "brier_mean": float(np.mean([f["brier"] for f in folds])),
        "trained_at": datetime.utcnow().isoformat(),
        "n_train": int(len(X)),
    }

    # Final model, calibrated — the dashboard shows probabilities, so they must mean something.
    final = CalibratedClassifierCV(
        build_pipeline(), method="isotonic", cv=TimeSeriesSplit(n_splits=5)
    )
    final.fit(X, y)

    joblib.dump(final, "models/landing_model.joblib")
    with open("models/metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)


if __name__ == "__main__":
    main()
```

### 7.4 The honesty section for your README

Write this out explicitly. It is the highest-signal paragraph in the whole repo:

> **On model performance.** Landing success is now a rare-failure problem: a model that always predicts "success" achieves ~98% accuracy while providing zero value. Reported accuracy figures — including the 83.3% commonly cited from the original IBM capstone — are artifacts of an 18-row test set, where every model scoring 15/18 appears identical. That figure carries a 95% confidence interval of roughly 59–96%, which is too wide to distinguish between models. This project therefore reports PR-AUC and Brier score under rolling-origin cross-validation, and maintains a live prediction log (§7.5) scored against launches that occurred after the model was trained.

### 7.5 The prediction log

```sql
CREATE TABLE IF NOT EXISTS ml.prediction_log (
    prediction_id   bigserial PRIMARY KEY,
    launch_id       text NOT NULL,
    predicted_at    timestamptz NOT NULL DEFAULT now(),
    model_version   text NOT NULL,
    scheduled_net   timestamptz,
    p_landing_success numeric NOT NULL,
    actual_outcome  boolean,          -- NULL until the launch completes
    scored_at       timestamptz,
    UNIQUE (launch_id, model_version, predicted_at)
);
```

`predict.py` scores every upcoming launch each week and inserts rows. `evaluate.py` back-fills `actual_outcome` for matured rows by joining to `fct_launch`, then recomputes a rolling Brier score and calibration curve. Surface both on the dashboard.

This is the single most impressive component of the project. Guard it: never overwrite a historical prediction, and always store `model_version` so you can attribute performance to a specific model.

### 7.6 Explainability

Compute SHAP values once per training run, persist the summary to `ml.feature_importance`, and render it in the dashboard. Answering *"reuse count and landing type dominate; payload mass matters less than expected"* is the actual analytical payoff — more valuable than any accuracy number.

---

## Part 8 — Phase 5: Serving (1 weekend)

### 8.1 Streamlit (public link)

Four pages, each mapping to a question from Part 1:

1. **Overview** — cadence, landing success trend, KPI tiles
2. **Reusability** — turnaround distribution over time, flights-per-booster by block, booster lifecycle Gantt
3. **Model** — SHAP importance, calibration curve, **live prediction-log track record**
4. **Upcoming** — next launches with predicted landing probability and confidence band

```python
# app/streamlit_app.py
import streamlit as st, pandas as pd, plotly.express as px
from src.ingest.db import engine

st.set_page_config(page_title="Falcon 9 Analytics", layout="wide")


@st.cache_data(ttl=3600)
def q(sql: str) -> pd.DataFrame:
    return pd.read_sql(sql, engine)


m = q("select * from analytics_marts.metrics_reusability_monthly")
c1, c2, c3 = st.columns(3)
c1.metric("Launches (12mo)", int(m.tail(12).launches.sum()))
c2.metric("Landing success (12mo)", f"{m.tail(12).landing_success_pct.mean():.1f}%")
c3.metric("Avg turnaround", f"{m.tail(12).avg_turnaround_days.mean():.0f} d")

st.plotly_chart(
    px.line(m, x="month", y="avg_turnaround_days", title="Booster turnaround time is compressing"),
    use_container_width=True,
)
```

Deploy free on Streamlit Community Cloud — and unlike Render's free tier, it won't cold-start for 50 seconds when a recruiter clicks your link.

**Chart titles should state findings, not label axes.** "Booster turnaround time is compressing" beats "Turnaround by Month." This is a small habit that reads as analytical maturity.

### 8.2 Power BI

Connect Power BI Desktop directly to Neon via the PostgreSQL connector, import the mart tables, and build a two-page report. Commit the `.pbix` and export page screenshots into `docs/`. Power BI is heavily requested in Indian analytics job listings — having both Power BI and a Python app covers both interview tracks.

Define measures in DAX properly (`Landing Success Rate = DIVIDE(...)`), don't just drop raw columns onto visuals.

---

## Part 9 — README template

```markdown
# Falcon 9 Analytics Platform

Automated pipeline tracking SpaceX booster reusability economics.
Refreshes weekly · Live dashboard · Self-scoring prediction log

[dashboard] [dbt docs] [CI badge] [last run badge]

![architecture](docs/architecture.png)

## What this answers
1. Booster turnaround time has fallen from X days to Y days since 20NN
2. Boosters now average N flights before retirement, up from M
3. Landing failures are driven primarily by <finding> (SHAP)
4. Live model track record: Brier score Z over N post-training predictions

## Architecture
Launch Library 2 → Postgres (raw) → dbt (staging/intermediate/marts) →
scikit-learn + LightGBM → Streamlit / Power BI. Orchestrated by GitHub Actions, weekly.

## Quickstart
git clone … && cp .env.example .env && make all

## Data model
Star schema — fct_launch, fct_booster_flight, dim_booster (SCD2), dim_pad, dim_orbit, dim_date.
Full dictionary: [dbt docs link]

## Methodology & limitations
- Chronological validation only; random splits leak future information
- Severe class imbalance — accuracy is not reported, PR-AUC and Brier are
- Cost-per-kg figures are MODELED ESTIMATES from published list prices; see assumptions.yml
- LL2 payload mass is incomplete pre-2015; Wikipedia backfill flagged via source_flag column

## Repo tour
…
```

Delete the IBM task checklist entirely. It's the clearest fingerprint of a course submission.

---

## Part 10 — Timeline

| Phase | Effort | Deliverable proving completion |
|---|---|---|
| 0 · Setup | ½ day | `make lint test` passes on empty DB |
| 1 · Ingestion | 1 weekend | `make ingest` twice → no duplicate rows |
| 2 · dbt models | 1–2 weekends | `dbt build` green; docs on GitHub Pages |
| 3 · Orchestration | 1 day | Green scheduled run visible in Actions |
| 4 · ML + pred log | 1 weekend | `metrics.json` committed; `pred_log` populating |
| 5 · Serving | 1 weekend | Public dashboard URL + `.pbix` |
| 6 · Docs & writeup | 1 weekend | README rewritten; blog post published |
| **Total** | **~6 weekends** | |

Ship each phase to `main` as it completes. A repo with steady commits across two months tells a better story than one with a single "final project" commit.

---

## Part 11 — Pitfalls

**Do:**
- Verify every LL2 field against a live response before writing a parser
- Keep raw JSONB — reparse locally rather than re-hitting a rate-limited API
- Make every step idempotent
- State the small-sample and imbalance limitations loudly; it reads as strength
- Label modeled cost figures as estimates, everywhere they appear

**Don't:**
- Add Kafka, Spark, or Kubernetes. A few thousand rows doesn't warrant them, and using them signals you can't judge when they're appropriate — the opposite of the impression you want
- Chase a headline accuracy number
- Leave pipeline logic in notebooks
- Commit credentials, `.pbix` data caches, or `models/*.joblib` over ~50MB (use Releases or DVC)
- Keep the original notebook filenames

---

## Part 12 — Interview talking points this earns you

Build this and you can speak credibly to:

- **Analytics engineering** — dimensional modeling, dbt layering, testing strategy, SCD Type 2
- **Data engineering** — idempotent ingestion, rate-limit handling, incremental loads, orchestration
- **ML rigour** — temporal validation, class imbalance, calibration, out-of-sample tracking
- **Judgment** — why you *didn't* use Spark; why accuracy was the wrong metric; how you handled two disagreeing sources

That last category is what most portfolio projects can't demonstrate, and it's what distinguishes a candidate who followed a tutorial from one who can be trusted with a production dataset.
