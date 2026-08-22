"""Score upcoming launches and append to ml.prediction_log.

Each weekly run predicts launches that have not happened yet and records the
probability with the model_version. We NEVER overwrite a historical prediction —
that is the whole point of the self-scoring log (guide §7.5).
"""

from __future__ import annotations

import logging
from pathlib import Path

import joblib
from sqlalchemy import text

from src.config import settings
from src.ingest.db import engine
from src.ml.features import FEATURES, load_scoring_frame

log = logging.getLogger(__name__)

INSERT_PRED = text(
    """
    INSERT INTO ml.prediction_log
        (launch_id, model_version, scheduled_net, p_landing_success)
    VALUES (:launch_id, :model_version, :scheduled_net, :p_landing_success)
    ON CONFLICT (launch_id, model_version, predicted_at) DO NOTHING
    """
)


def run() -> int:
    model_path = Path(settings.model_dir) / "landing_model.joblib"
    if not model_path.exists():
        log.warning("No trained model at %s; run train first.", model_path)
        return 0

    df = load_scoring_frame()
    if df.empty:
        log.info("No upcoming landing-attempt launches to score.")
        return 0

    model = joblib.load(model_path)
    probs = model.predict_proba(df[FEATURES])[:, 1]

    n = 0
    with engine.begin() as conn:
        for (_, row), p in zip(df.iterrows(), probs, strict=True):
            conn.execute(
                INSERT_PRED,
                {
                    "launch_id": row["launch_id"],
                    "model_version": settings.model_version,
                    "scheduled_net": row["launched_at"],
                    "p_landing_success": float(p),
                },
            )
            n += 1
    log.info("Logged %d predictions (model_version=%s)", n, settings.model_version)
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
