"""Shared sklearn Pipeline factory.

Encoders and imputers live INSIDE the pipeline so they are fit within each CV
fold — fitting on the full frame first would leak the test distribution into
training.
"""

from __future__ import annotations

from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.ml.features import CATEGORICAL, NUMERIC


def build_pipeline() -> Pipeline:
    pre = ColumnTransformer(
        [
            (
                "num",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="median")),
                        ("sc", StandardScaler()),
                    ]
                ),
                NUMERIC,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="most_frequent")),
                        ("oh", OneHotEncoder(handle_unknown="ignore", min_frequency=3)),
                    ]
                ),
                CATEGORICAL,
            ),
        ]
    )
    clf = LGBMClassifier(
        n_estimators=400,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=10,
        class_weight="balanced",
        random_state=42,
        verbose=-1,
    )
    return Pipeline([("pre", pre), ("clf", clf)])
