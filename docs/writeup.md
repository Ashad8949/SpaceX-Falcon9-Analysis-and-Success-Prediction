# Writeup — one non-obvious finding (draft)

> The repo is the evidence; this writeup is the pitch. Publish a trimmed version
> as a blog post / LinkedIn article with the architecture diagram. Fill the
> bracketed numbers once the pipeline has run against real data.

## Hook

Everyone knows SpaceX reuses boosters. The interesting question isn't *whether*
they land — it's how fast the economics changed, and whether a model can tell you
anything you couldn't read off a trend line.

## The finding

_[e.g. "Booster turnaround compressed from ~X months in 20NN to ~Y days by 20NN,
but the last Z-day drop came almost entirely from a single block upgrade, not a
gradual trend."]_ Back it with the `metrics_reusability_monthly` chart.

## Why the usual accuracy number is a trap

Landing is now a rare-*failure* problem. A model that always predicts "success"
scores ~98% accuracy and is useless. The 83.3% figure from the original IBM
capstone comes from an 18-row test set — its 95% CI is roughly 59–96%, too wide to
separate any two models. This project reports **PR-AUC and Brier score under
chronological cross-validation**, and keeps a **live prediction log** scored
against launches that happened *after* the model was trained.

## What actually predicts a landing failure

From SHAP on the current model: _[reuse count and landing type dominate; payload
mass matters less than expected]_. That is the analytical payoff — more useful than
any single accuracy number.

## The under-explored angle: schedule slip

By snapshotting each launch's NET weekly, the pipeline measures how far launches
move from first announcement to liftoff — _[median slip of N days; pad P slips
most]_. Operational analytics a SpaceX-only, ML-only dataset can't touch.

## Architecture (one paragraph)

Launch Library 2 → Postgres (raw JSONB) → dbt (star schema + SCD2 snapshots) →
LightGBM with chronological CV → Streamlit / Power BI, orchestrated weekly by
GitHub Actions. Deliberately no Spark/Kafka/Airflow — the dataset is a few thousand
rows and the judgment to *not* reach for them is part of the point.

## Honesty note

Cost-per-kg figures are **modeled estimates** from `assumptions.yml`, not SpaceX
internal numbers, and are labeled as such everywhere.
