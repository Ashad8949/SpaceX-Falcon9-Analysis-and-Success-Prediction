# Notebooks — exploration only

These are the original IBM-capstone notebooks, kept for narrative and EDA. **No
pipeline logic lives here.** Anything the scheduled pipeline needs has been moved
to `src/` and `dbt/`. If you change analysis that the platform depends on, change
it there, not in a notebook.

| Notebook | Purpose |
|---|---|
| `01_data_collection_api.ipynb` | Original SpaceX REST API collection (superseded by `src/ingest`) |
| `02_webscraping.ipynb` | Wikipedia scraping exploration |
| `03_data_wrangling.ipynb` | Feature/label wrangling |
| `04_eda_dataviz.ipynb` | Pandas/Matplotlib EDA |
| `05_eda_sql.ipynb` | SQL EDA |
| `06_folium_maps.ipynb` | Launch-site geospatial analysis |
| `07_ml_prediction.ipynb` | Original ML modeling (superseded by `src/ml`) |
