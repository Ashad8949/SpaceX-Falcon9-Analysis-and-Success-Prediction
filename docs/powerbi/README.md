# Power BI report

Power BI is heavily requested in Indian analytics job listings, so the project
ships both a Python (Streamlit) app and a Power BI report — covering both
interview tracks.

## Connect

1. **Get Data → PostgreSQL database** (Power BI Desktop has a native connector).
2. Host/database from your Neon/Supabase connection string; **Import** mode.
3. Load the mart tables only (never `raw`):
   `fct_launch`, `dim_booster`, `dim_launchpad`, `dim_orbit`, `dim_date`,
   `metrics_reusability_monthly`, `metrics_launch_economics`, `metrics_schedule_slip`.
4. Model view → relate `fct_launch[pad_key] → dim_launchpad[pad_key]`,
   `fct_launch[orbit_key] → dim_orbit[orbit_key]`,
   `fct_launch[booster_key] → dim_booster[booster_key]`,
   `fct_launch[launch_date_key] → dim_date[date_key]`.

## Define measures in DAX (don't drop raw columns on visuals)

```dax
Total Launches      = COUNTROWS ( fct_launch )

Completed Launches  = CALCULATE ( [Total Launches], fct_launch[is_completed] = TRUE )

Landing Attempts    = CALCULATE ( [Total Launches], fct_launch[landing_attempted] = TRUE )

Successful Landings = CALCULATE ( [Total Launches], fct_launch[landing_success] = TRUE )

Landing Success Rate =
    DIVIDE ( [Successful Landings], [Landing Attempts] )

Reflight Share =
    DIVIDE (
        CALCULATE ( [Total Launches], fct_launch[booster_flight_seq] > 1 ),
        [Completed Launches]
    )

Avg Turnaround (days) =
    AVERAGEX (
        FILTER ( fct_launch, fct_launch[booster_flight_seq] > 1 ),
        fct_launch[calc_turnaround_days]
    )

Median Slip (days) =
    MEDIANX ( metrics_schedule_slip, metrics_schedule_slip[slip_days] )
```

## Two-page report

- **Page 1 — Cadence & landings:** launches by month, `Landing Success Rate` KPI,
  success rate trend, map from `dim_launchpad` lat/long.
- **Page 2 — Reusability & slip:** `Avg Turnaround` trend, `Reflight Share` by
  block, `Median Slip` by pad.

## Commit convention

Commit `spacex.pbix` here and export page screenshots to `docs/powerbi/*.png`.
Do **not** commit the `.pbix` data cache if it pushes the file over ~50 MB — use a
GitHub Release instead.
