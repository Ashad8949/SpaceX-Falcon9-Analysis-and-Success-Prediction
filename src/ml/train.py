"""Train the landing-success model with rolling-origin (chronological) CV.

Why not train_test_split(shuffle=True)? Because it leaks the future: 2020 rows
would help predict 2016 rows. Every fold here trains on the past and tests on
the future. We report PR-AUC and Brier score (not accuracy — a model that always
predicts "success" scores ~98% and is useless).

Artifacts written to models/: landing_model.joblib, metrics.json.
SHAP importance is persisted to ml.feature_importance.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import average_precision_score, brier_score_loss, recall_score
from sklearn.model_selection import TimeSeriesSplit

from src.config import settings
from src.ml.features import FEATURES, TARGET, load_training_frame
from src.ml.pipeline import build_pipeline

log = logging.getLogger(__name__)


def _cross_validate(X: pd.DataFrame, y: pd.Series) -> list[dict]:
    folds = []
    for tr, te in TimeSeriesSplit(n_splits=5).split(X):
        pipe = build_pipeline().fit(X.iloc[tr], y.iloc[tr])
        prob = pipe.predict_proba(X.iloc[te])[:, 1]
        folds.append(
            {
                "pr_auc": float(average_precision_score(y.iloc[te], prob)),
                "brier": float(brier_score_loss(y.iloc[te], prob)),
                "recall_failure": float(
                    recall_score(
                        y.iloc[te],
                        (prob > 0.5).astype(int),
                        pos_label=0,
                        zero_division=0,
                    )
                ),
                "n_test": int(len(te)),
                "n_failures": int((y.iloc[te] == 0).sum()),
            }
        )
    return folds


def _persist_shap(final_model, X: pd.DataFrame, trained_at: str) -> None:
    """Best-effort SHAP summary -> ml.feature_importance. Never fatal."""
    try:
        import shap

        from src.ingest.db import engine

        # Explain the underlying LightGBM on transformed features.
        base = build_pipeline().fit(X, _y_cache["y"])
        pre = base.named_steps["pre"]
        clf = base.named_steps["clf"]
        Xt = pre.transform(X)
        names = pre.get_feature_names_out()
        vals = shap.TreeExplainer(clf).shap_values(Xt)
        if isinstance(vals, list):  # older shap returns per-class
            vals = vals[1]
        mean_abs = np.abs(vals).mean(axis=0)
        rows = pd.DataFrame(
            {
                "model_version": settings.model_version,
                "trained_at": trained_at,
                "feature": names,
                "mean_abs_shap": mean_abs,
            }
        )
        rows.to_sql(
            "feature_importance", engine, schema="ml", if_exists="append", index=False
        )
        log.info("Persisted SHAP importance for %d features", len(rows))
    except Exception as exc:  # noqa: BLE001 — explainability is optional
        log.warning("Skipping SHAP persistence: %s", exc)


_y_cache: dict = {}


def main() -> None:
    df = load_training_frame()
    if df.empty:
        log.warning("No training rows available; skipping training.")
        return
    X, y = df[FEATURES], df[TARGET].astype(int)
    _y_cache["y"] = y

    folds = _cross_validate(X, y)
    trained_at = datetime.now(timezone.utc).isoformat()
    metrics = {
        "folds": folds,
        "pr_auc_mean": float(np.mean([f["pr_auc"] for f in folds])),
        "pr_auc_std": float(np.std([f["pr_auc"] for f in folds])),
        "brier_mean": float(np.mean([f["brier"] for f in folds])),
        "trained_at": trained_at,
        "model_version": settings.model_version,
        "n_train": int(len(X)),
        "n_failures_total": int((y == 0).sum()),
    }

    # Final model, calibrated — the dashboard shows probabilities, so they must
    # mean something. Isotonic calibration under a chronological inner CV.
    final = CalibratedClassifierCV(
        build_pipeline(), method="isotonic", cv=TimeSeriesSplit(n_splits=5)
    )
    final.fit(X, y)

    model_dir = Path(settings.model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, model_dir / "landing_model.joblib")
    (model_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    log.info(
        "Trained model_version=%s  PR-AUC=%.3f±%.3f  Brier=%.3f  n=%d",
        settings.model_version,
        metrics["pr_auc_mean"],
        metrics["pr_auc_std"],
        metrics["brier_mean"],
        metrics["n_train"],
    )

    _persist_shap(final, X, trained_at)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
