"""Grade matured predictions and recompute the live track record.

Back-fills actual_outcome for prediction_log rows whose launch has since
completed (joined to fct_launch), then reports a rolling Brier score. This is
out-of-sample performance on genuinely unseen future events — the most valuable
component of the project.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from src.config import settings

log = logging.getLogger(__name__)

# Match a matured prediction to its realized landing outcome.
SCORE_MATURED = text(
    """
    UPDATE ml.prediction_log p
    SET actual_outcome = f.landing_success,
        scored_at      = now()
    FROM analytics_marts.fct_launch f
    WHERE p.launch_id = f.launch_id
      AND p.actual_outcome IS NULL
      AND f.is_completed
      AND f.landing_attempted
      AND f.landing_success IS NOT NULL
    """
)


def _calibration_bins(p: pd.Series, y: pd.Series, n_bins: int = 10) -> list[dict]:
    """Reliability curve: mean predicted vs observed frequency per probability bin.

    A well-calibrated model has mean_predicted ≈ observed_rate in every bin.
    """
    df = pd.DataFrame({"p": p.to_numpy(), "y": y.to_numpy()})
    edges = [i / n_bins for i in range(n_bins + 1)]
    df["bin"] = pd.cut(df["p"], bins=edges, include_lowest=True)
    out = []
    for interval, g in df.groupby("bin", observed=True):
        out.append(
            {
                "bin_mid": float((interval.left + interval.right) / 2),
                "mean_predicted": float(g["p"].mean()),
                "observed_rate": float(g["y"].mean()),
                "n": int(len(g)),
            }
        )
    return out


def run() -> dict:
    from src.ingest.db import engine

    with engine.begin() as conn:
        result = conn.execute(SCORE_MATURED)
        log.info("Scored %s newly matured predictions", result.rowcount)

    scored = pd.read_sql(
        """
        select p_landing_success, actual_outcome, model_version, scored_at
        from ml.prediction_log
        where actual_outcome is not null
        order by scored_at
        """,
        engine,
    )

    summary: dict = {"n_scored": int(len(scored))}
    if not scored.empty:
        y = scored["actual_outcome"].astype(int)
        p = scored["p_landing_success"].astype(float)
        summary["brier"] = float(((p - y) ** 2).mean())
        # Rolling Brier over the most recent 40 graded predictions.
        recent = scored.tail(40)
        yr = recent["actual_outcome"].astype(int)
        pr = recent["p_landing_success"].astype(float)
        summary["brier_rolling_40"] = float(((pr - yr) ** 2).mean())
        summary["calibration"] = _calibration_bins(p, y)

    out = Path(settings.model_dir) / "track_record.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2))
    log.info("Track record: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
