# Legacy artifacts

Superseded by the platform in `src/`, `dbt/`, and `app/`. Kept for reference and
because the original Render dashboard still points at `spacex_dash_app.py`.

- `spacex_dash_app.py` — original Plotly Dash app (replaced by `app/streamlit_app.py`)
- `spacex_launch_dash.csv`, `spacex_web_scraped.csv`, `dataset_part_*.csv` — static
  CSV snapshots the old notebooks produced; the pipeline now regenerates these
  from the warehouse.
- `requirements.txt` — pinned deps for the legacy Dash app only. The project uses
  `pyproject.toml`.
