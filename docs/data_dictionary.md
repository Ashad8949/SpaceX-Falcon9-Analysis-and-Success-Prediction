# Data dictionary

Generated in full by `dbt docs generate` (browsable lineage graph). This file is
the human summary of the star schema.

## Raw layer (`raw`)

| Table | Grain | Notes |
|---|---|---|
| `raw.launches` | one row per launch | Full LL2 JSON in `payload` (JSONB); reparse without re-fetching. |
| `raw.launch_net_history` | launch × distinct NET | Append-on-change NET observations; basis for schedule-slip analytics. |
| `raw.wikipedia_payload_mass` | payload | Mass backfill scraped from Wikipedia (pre-2015 gaps). Carries `source_url`. |

## Staging (`analytics_staging`, views)

| Model | Grain | Notes |
|---|---|---|
| `stg_ll2__launches` | launch | JSON flattened to typed columns; Falcon-only filter. |
| `stg_wikipedia__payload_mass` | payload | Cleaned Wikipedia mass rows. |

## Intermediate (`analytics_intermediate`, views)

| Model | Grain | Notes |
|---|---|---|
| `int_booster_flights` | booster × flight | Reuse sequence, turnaround (API vs computed), landing outcome. |

## Marts (`analytics_marts`, tables)

| Model | Grain | Key columns |
|---|---|---|
| `fct_launch` | launch | `launch_id`, `booster_serial`, `booster_flight_seq`, `landing_success`, `is_completed` |
| `dim_booster` | booster | `booster_key`, `total_flights`, `status`, `block_version` (current state) |
| `dim_launchpad` | pad | `pad_key`, `pad_name`, lat/long |
| `dim_orbit` | orbit | `orbit_key`, `orbit_abbrev`, `orbit_name` |
| `dim_date` | day | conformed date spine incl. forward window |
| `metrics_reusability_monthly` | month | launches, reflights, avg turnaround, landing success % |
| `metrics_launch_economics` | quarter | physical reuse drivers (dollar model applied in dashboard) |
| `metrics_schedule_slip` | launch | first vs final NET, slip in days, revision count |
| `mart_launch_features` | launch | leakage-safe ML features |

## Snapshots (`snapshots`)

| Snapshot | Strategy | Tracks |
|---|---|---|
| `booster_status_snapshot` | check | `total_flights`, `status`, `block_version` — SCD Type 2 booster history |

## ML (`ml`)

| Table | Grain | Notes |
|---|---|---|
| `ml.prediction_log` | prediction | Self-scoring log; `actual_outcome` back-filled once launch matures. |
| `ml.feature_importance` | feature × run | Persisted mean-abs SHAP per training run. |

## Key modeling decisions

- **Booster flight sequence** comes from LL2 `launcher_flight_number` (there is no
  `previous_flights` field). We also recompute it via `row_number()` and a warn-level
  test asserts the two agree.
- **Turnaround** is stored twice — API `turn_around_time_days` and computed from
  consecutive NETs — with a warn-level test on their agreement.
- **No leakage**: `mart_launch_features` includes only pre-liftoff-knowable columns;
  `launches_last_90d` uses a strict `<` on launch time.
