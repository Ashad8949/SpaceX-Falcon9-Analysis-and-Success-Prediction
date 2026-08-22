# Falcon 9 Analytics Platform

Automated pipeline tracking SpaceX booster **reusability economics** — from raw
API to a self-scoring prediction log.

**Refreshes weekly · Star-schema warehouse · Honest ML with a live track record**

[Dashboard](https://spacex-a3vh.onrender.com) · dbt docs (GitHub Pages) · see `.github/workflows` for CI + scheduled-run status

Architecture diagram: [docs/architecture.md](docs/architecture.md)

---

## What this answers

The whole platform serves seven questions about booster reusability economics:

| # | Question | Type | Answered in |
|---|---|---|---|
| Q1 | How has booster turnaround time (days between flights) trended? | Descriptive | `metrics_reusability_monthly` |
| Q2 | How many flights does a booster achieve before retirement, by block? | Descriptive | `dim_booster` + snapshot |
| Q3 | Which factors predict a landing failure? | Diagnostic | `src/ml` + SHAP |
| Q4 | What's the probability of success for upcoming launches? | Predictive | `ml.prediction_log` |
| Q5 | How has implied cost-per-kg to LEO moved as reuse increased? | **Modeled estimate** | `metrics_launch_economics` + `assumptions.yml` |
| Q6 | How far do launches slip from first announcement to liftoff? | Operational | `metrics_schedule_slip` |
| Q7 | Who is the customer, and where do the payloads actually go? | Descriptive | `fct_launch` mission fields |

> ⚠️ **On Q5:** SpaceX does not publish internal costs. Every cost figure is a
> **modeled estimate** built from published list prices and analyst assumptions,
> stated openly in [`assumptions.yml`](assumptions.yml) and labeled as such in the
> dashboard. It is not a SpaceX number.

## Architecture

Launch Library 2 + Wikipedia → **Postgres (raw JSONB)** → **dbt**
(staging → intermediate → marts, plus SCD2 snapshots) → **scikit-learn + LightGBM**
→ **Streamlit / Power BI**. Orchestrated by **GitHub Actions**, weekly. Full diagram
in [docs/architecture.md](docs/architecture.md).

Deliberately *not* used: Kafka, Spark, Airflow, Kubernetes — a few-thousand-row
dataset doesn't warrant them.

## Quickstart

```bash
git clone <repo> && cd spacex-analytics
python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # fill in DATABASE_URL (free Postgres on Neon/Supabase)

make all                    # schema → ingest → dbt build → train → predict → score
streamlit run app/streamlit_app.py
```

`make all` reproducing the entire project from an empty database is the point.

Individual stages: `make schema | ingest | transform | train | predict`.
Develop ingestion against the cached `lldev` endpoint (default in `.env.example`);
point `LL2_BASE_URL` at `ll.thespacedevs.com` for production.

## Data model

Star schema — `fct_launch`, `int_booster_flights`, `dim_booster` (SCD2 history via
snapshot), `dim_launchpad`, `dim_orbit`, `dim_date`, plus metric marts. Full
dictionary in [docs/data_dictionary.md](docs/data_dictionary.md); browsable lineage
via `dbt docs generate`.

## Methodology & limitations

- **Chronological validation only.** Random `train_test_split` leaks the future;
  every CV fold trains on the past and tests on the future (`TimeSeriesSplit`).
- **Severe class imbalance — and we report where that leaves us.** Only **16 of 657**
  landing attempts failed (a 2.4% base rate), so a constant "success" prediction
  scores ~98% accuracy while providing zero value. Accuracy is therefore not
  reported anywhere. But the honest finding goes further than "use PR-AUC instead":
  chronological splitting puts nearly all the failures in the earliest folds, so
  **4 of 5 CV folds contain zero failures** and their PR-AUC of 1.000 means
  "nothing to get wrong", not "perfect". Recall on failures is **0.00 in every
  fold** — the model never flags a landing that goes on to fail. What survives is
  the **Brier score** (0.0022), because it grades the probability rather than the
  ranking. The Model page leads with this rather than burying it. The oft-cited
  83.3% from the original IBM capstone is an artifact of an 18-row test set
  (95% CI ≈ 59–96%); reporting a degenerate PR-AUC instead would be the same
  mistake in a newer costume.
- **The dominant feature is a clock.** SHAP puts `days_since_program_start` first
  by a wide margin — the model is mostly learning "later launches succeed". True,
  unsurprising, and not transferable to a new vehicle.
- **Live track record.** `ml.prediction_log` scores launches that occur *after* the
  model was trained — genuine out-of-sample performance, not a re-run of a split.
  It currently holds 24 pending predictions and **0 graded**, so there is no
  out-of-sample claim yet and the Model page does not make one; the calibration
  curve appears once the logged launches have actually flown.
- **Modeled cost figures** are estimates from `assumptions.yml`, labeled everywhere,
  and adjustable live on the Economics page so a reader can test how much the
  conclusion depends on them. On the default assumptions they produce a result worth
  stating plainly: **reuse does not lower the customer's price per kilogram.**
  Recovering the booster costs ~24% of LEO capacity while the flight-proven discount
  is only ~10%, so a reflown launch models at ~$3,608/kg against ~$3,059/kg
  expendable. The saving from reuse is a *margin* story — first stages not built —
  not a price story.
- **SpaceX is now its own biggest customer.** Starlink went from nothing before
  2018 to **77% of the manifest**, derived from the mission record rather than
  assumed. This reframes Q5: when three-quarters of flights carry your own
  satellites, the price a customer pays per kilogram largely stops being the
  number that matters. Reuse is not a pricing lever so much as the thing that
  makes a self-funded constellation affordable — which is why the modelled
  cost-per-kg curve can rise while reuse is obviously working.
- **The destination scene shows orbit classes, not orbits.** LL2 records a
  class (LEO/GTO/SSO), never orbital elements — no perigees, no inclinations, no
  TLEs. So no marker is a real satellite position, and the figure says so.
  Radius is the published nominal altitude for the class on a compressed scale,
  latitude sits in the inclination band that class is genuinely flown at, and
  each class is spread across several orbital planes at different right
  ascensions — a real constellation is, and threading a whole class onto one
  circle is what makes a shell read as a flat fan. A payload's position along
  its ring comes from its launch date, and it then travels at a Kepler-scaled
  rate so inner shells move faster. Colour switches between customer, orbit
  (a sequential ramp, because altitude is ordered) and mission type (five
  categories plus Other, with the legend clickable to isolate one). The sun
  sits at the real seasonal declination for the date on the clock. Launch sites,
  dates and booster outcomes — recovered, lost, expended — are real. The scene
  renders in WebGL and pulls one Three.js module from a CDN; if that is blocked
  it says so and the accompanying table still carries the finding.
- **Payload mass** is incomplete pre-2015 in LL2; Wikipedia backfill is flagged via
  `source_url`.

## Repo tour

```
src/ingest/   LL2 client, idempotent upsert, loaders, DDL bootstrap
src/ml/       leakage-safe features, chronological training, predict, self-score
dbt/          staging → intermediate → marts, snapshots, singular + generic tests
app/          Streamlit dashboard — see below
sql/          warehouse bootstrap DDL
docs/         architecture, data dictionary, implementation guide, presentation
notebooks/    original capstone notebooks — exploration ONLY
legacy/       superseded Dash app + static CSVs
tests/        pytest for src/
.streamlit/   theme tokens (light + dark palettes, chart colours, type)
```

## Dashboard

Six pages — Overview, Reusability, Economics, Missions, Model, Upcoming — with a
shared design system rather than default Streamlit chrome. Overview carries a launch-site
map: four sites, marker area by launch count, a region switch that separates the
two Florida pads (5.5 km apart, one dot at world scale), and a per-site record
panel. It uses Plotly's `Scattergeo`, so it needs no tile server, API token or
outbound request — a Mapbox basemap renders locally and then fails silently
behind a strict CSP.

```
app/streamlit_app.py   entry: page config, masthead, navigation
app/theme.py           design system: tokens, CSS, Plotly chrome, components
app/queries.py         every SQL read, cached, in one place
app/filters.py         the shared year / vehicle filter bar
app/sites_map.py       the launch-site map and its per-site record panel
app/orbit3d.py         the WebGL destination scene (Three.js)
app/orbit_view.py      the searchable mission browser
app/assets/            scene template + Natural Earth coastlines (public domain)
app/page_*.py          one module per page, each exposing render()
```

Deployment is described by [`render.yaml`](render.yaml) — `DATABASE_URL` is set in
the Render dashboard, never in the file. Note that `models/*.joblib` is gitignored,
so a fresh deploy serves the warehouse and the logged predictions but cannot score
a newly ingested launch until `make train` has run on the host.

Two conventions worth knowing before editing it:

- **Chart titles state the finding, not the axes** — "Turnaround compressed from
  months to weeks", never "Turnaround by month". If the data stops supporting the
  title, the title changes.
- **Colours are validated, not chosen.** The categorical palette and the
  landing-outcome trio were run through a colour-vision-deficiency and contrast
  validator against both the light (`#fcfcfb`) and dark (`#0d0d0d`) surfaces; the
  results are recorded in the `app/theme.py` docstring. Light mode has two slots
  below 3:1 contrast, which is why every chart ships a "Show the numbers" table
  underneath it — that table is the accessibility relief, not decoration.

## Status

Running. The warehouse holds 824 launches through August 2026, the pipeline
refreshes weekly on GitHub Actions, and the prediction log grades itself as
logged launches fly. See [docs/implementation-guide.md](docs/implementation-guide.md)
for the phased build plan and the reasoning behind each decision.

The launch and landing data originally came from a course exercise; everything
here — the warehouse, the transformation layer, the scheduling, the validation
strategy, the dashboard and every finding above — was built from scratch around
it. The original notebooks are kept in `notebooks/` as an exploration record.
