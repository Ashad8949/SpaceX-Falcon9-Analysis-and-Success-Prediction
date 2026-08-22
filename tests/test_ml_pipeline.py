"""ML pipeline smoke test — no warehouse required.

Verifies the ColumnTransformer handles the declared feature schema (numeric +
categorical, with missing values) and that chronological CV runs end to end.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.ml.features import CATEGORICAL, FEATURES, NUMERIC


def _synthetic(n: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "booster_flight_seq": rng.integers(1, 15, n),
            "days_since_prev_flight": rng.integers(20, 400, n).astype(float),
            "payload_mass_kg": rng.uniform(2000, 16000, n),
            "orbit_abbrev": rng.choice(["LEO", "GTO", "SSO"], n),
            "pad_name": rng.choice(["LC-39A", "SLC-40", "SLC-4E"], n),
            "landing_type": rng.choice(["ASDS", "RTLS"], n),
            "booster_block": rng.choice(["Block 4", "Block 5"], n),
            "days_since_program_start": rng.integers(0, 5000, n),
            "launches_last_90d": rng.integers(0, 20, n),
        }
    )
    # Inject some missingness the imputers must absorb.
    df.loc[df.sample(frac=0.1, random_state=1).index, "payload_mass_kg"] = np.nan
    return df


def test_feature_partition_is_exhaustive():
    assert set(NUMERIC) | set(CATEGORICAL) == set(FEATURES)
    assert not (set(NUMERIC) & set(CATEGORICAL))


def test_pipeline_fits_and_predicts_proba():
    pytest.importorskip("lightgbm")
    from src.ml.pipeline import build_pipeline

    X = _synthetic()
    y = (X["booster_flight_seq"] > 5).astype(int)  # learnable signal
    pipe = build_pipeline().fit(X, y)
    proba = pipe.predict_proba(X)[:, 1]
    assert proba.shape == (len(X),)
    assert ((proba >= 0) & (proba <= 1)).all()


def test_timeseries_cv_runs():
    pytest.importorskip("lightgbm")
    from sklearn.model_selection import TimeSeriesSplit

    from src.ml.pipeline import build_pipeline

    X = _synthetic()
    y = (X["booster_flight_seq"] > 5).astype(int)
    for tr, te in TimeSeriesSplit(n_splits=3).split(X):
        pipe = build_pipeline().fit(X.iloc[tr], y.iloc[tr])
        assert pipe.predict_proba(X.iloc[te]).shape[0] == len(te)
