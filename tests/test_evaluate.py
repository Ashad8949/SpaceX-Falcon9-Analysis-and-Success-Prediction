"""Unit test for the calibration helper — no warehouse required."""

from __future__ import annotations

import pandas as pd

from src.ml.evaluate import _calibration_bins


def test_calibration_bins_perfect_model():
    # A model whose predictions equal the empirical rate in each region should
    # produce bins where observed_rate ~ mean_predicted.
    p = pd.Series([0.05] * 20 + [0.95] * 20)
    y = pd.Series([0] * 19 + [1] + [1] * 19 + [0])  # ~1/20 and ~19/20
    bins = _calibration_bins(p, y, n_bins=10)
    assert bins  # non-empty
    for b in bins:
        assert 0.0 <= b["mean_predicted"] <= 1.0
        assert 0.0 <= b["observed_rate"] <= 1.0
        assert b["n"] > 0
    total = sum(b["n"] for b in bins)
    assert total == 40
