"""Model — what the classifier actually does, including where it fails.

This page deliberately leads with the class balance rather than a headline
score. At the current base rate the folds barely contain a failure, which makes
fold-level ranking metrics unstable to the point of being decorative. Showing
that is more useful than quoting the number it produces.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import queries as Q
import streamlit as st
import theme as T


def render() -> None:
    launches = Q.launches()
    metrics = Q.model_json("metrics.json")
    track = Q.model_json("track_record.json")

    if not metrics:
        st.info("No trained model yet. Run `make train`.")
        return

    _base_rate(launches, metrics)
    _fold_reality(metrics)
    _failure_trend(launches)
    _importance()
    _track_record(track)


# --------------------------------------------------------------------------- #


def _base_rate(launches: pd.DataFrame, metrics: dict) -> None:
    attempts = launches[launches["landing_attempted"].fillna(False)]
    n_att = len(attempts)
    n_fail = int((~attempts["landing_success"].fillna(True)).sum())
    rate = 100 * n_fail / n_att if n_att else float("nan")

    c = st.columns(4, gap="small")
    c[0].metric("Landing attempts", f"{n_att:,}", help="The supervised set.")
    c[1].metric(
        "Failures to learn from",
        f"{n_fail:,}",
        help="The positive class. Everything the model could know about failure "
        "comes from these rows.",
    )
    c[2].metric(
        "Failure base rate",
        f"{rate:.1f}%",
        help="Predicting 'success' every time is right this often minus 100.",
    )
    c[3].metric(
        "Training rows",
        f"{metrics.get('n_train', 0):,}",
        help=f"Model {metrics.get('model_version', '—')}, "
        f"trained {str(metrics.get('trained_at', ''))[:10]}.",
    )

    T.note(
        f"<strong>Read this before the scores.</strong> Only {n_fail} of {n_att:,} landing "
        f"attempts failed — a {rate:.1f}% base rate. A model that answers "
        "&ldquo;success&rdquo; unconditionally is right "
        f"{100 - rate:.1f}% of the time and is worth nothing. That is why accuracy is not "
        "reported anywhere on this page, and it is also why the ranking metrics below "
        "should be read as unstable rather than good.",
        caveat=True,
    )


def _fold_reality(metrics: dict) -> None:
    folds = metrics.get("folds") or []
    if not folds:
        return

    T.section(
        "The cross-validation folds barely contain a failure",
        eyebrow="Validation",
        body="Rolling-origin splits: every fold trains on the past and tests on the future, "
        "which is the right design. But chronological splitting concentrates the failures "
        "in the earliest folds, so the later test windows have almost no positive class "
        "left to score against.",
    )

    f = pd.DataFrame(folds)
    f.insert(0, "fold", [f"Fold {i + 1}" for i in range(len(f))])
    f = f.rename(
        columns={
            "n_test": "Test rows",
            "n_failures": "Failures in test",
            "pr_auc": "PR-AUC",
            "brier": "Brier",
            "recall_failure": "Recall on failures",
        }
    )

    degenerate = int((f["Failures in test"] == 0).sum())
    caught = float(f["Recall on failures"].max())

    st.dataframe(
        f[["fold", "Test rows", "Failures in test", "PR-AUC", "Brier", "Recall on failures"]],
        hide_index=True,
        use_container_width=True,
        column_config={
            "fold": st.column_config.TextColumn("Fold", width="small"),
            "Failures in test": st.column_config.NumberColumn(
                "Failures in test", help="Positive-class rows available to score.", format="%d"
            ),
            "PR-AUC": st.column_config.NumberColumn(format="%.3f"),
            "Brier": st.column_config.NumberColumn(format="%.4f"),
            "Recall on failures": st.column_config.NumberColumn(format="%.2f"),
        },
    )

    msg = (
        f"<strong>What the table says.</strong> {degenerate} of {len(f)} folds contain "
        "<em>zero</em> failures, so their PR-AUC is computed against an empty positive class "
        "and carries no information — a 1.000 there means &ldquo;nothing to get wrong&rdquo;, "
        "not &ldquo;perfect&rdquo;. "
    )
    if caught == 0:
        msg += (
            "Across every fold the recall on failures is <strong>0.00</strong>: the model "
            "never once flags a landing that goes on to fail. The honest summary is that at "
            "a ~2% base rate this target is not learnable from these features, and the "
            "calibrated probabilities are useful while the ranking claim is not."
        )
    T.note(msg, caveat=True)

    st.caption(
        "The Brier score is the one number here that survives the imbalance, because it "
        "scores the probability rather than the ranking — "
        f"mean {metrics.get('brier_mean', float('nan')):.4f} across folds."
    )


def _failure_trend(launches: pd.DataFrame) -> None:
    T.section(
        "The signal disappeared as the programme matured",
        eyebrow="Why the base rate collapsed",
        body="Landing attempts and failures per year. The failures are concentrated in the "
        "2015–2018 learning period; a model trained chronologically is asked to predict "
        "an outcome that has since stopped happening.",
    )
    t = T.tokens()
    att = launches[launches["landing_attempted"].fillna(False)].copy()
    att["year"] = att["launched_at"].dt.year
    g = (
        att.groupby("year")
        .agg(
            attempts=("launch_id", "size"),
            failures=("landing_success", lambda s: int((~s.fillna(True)).sum())),
        )
        .reset_index()
    )
    g["failure_rate_pct"] = (100 * g["failures"] / g["attempts"]).round(1)

    fig = px.bar(g, x="year", y="failure_rate_pct")
    fig.update_traces(
        marker_color=t["outcome"]["Failure"],
        showlegend=False,
        customdata=np.stack([g["failures"], g["attempts"]], axis=-1),
        hovertemplate="%{y:.1f}% failed<br>%{customdata[0]} of %{customdata[1]} attempts"
        "<extra></extra>",
    )
    T.style(fig, height=300, y_title="Landing failure rate", percent=True, legend=False)
    T.chart(fig, g, key="md_failrate")


def _importance() -> None:
    fi = Q.feature_importance()
    if fi.empty:
        return

    T.section(
        "What the model leans on — and why that is a warning sign",
        eyebrow="SHAP importance",
        body="Mean absolute SHAP value per feature on the most recent training run.",
    )
    t = T.tokens()
    top = fi.head(12).sort_values("mean_abs_shap")
    top["label"] = top["feature"].str.replace(r"^(num|cat)__", "", regex=True).str.replace("_", " ")
    fig = px.bar(top, x="mean_abs_shap", y="label", orientation="h")
    fig.update_traces(
        marker_color=t["categorical"][0],
        showlegend=False,
        hovertemplate="%{y}: %{x:.3f}<extra></extra>",
    )
    T.style(fig, height=380, x_title="Mean |SHAP|", y_title="", legend=False)
    fig.update_xaxes(showgrid=True, gridcolor=t["grid"])
    fig.update_yaxes(showgrid=False)
    T.chart(fig, fi, key="md_shap")

    leader = fi["feature"].iloc[0].replace("num__", "").replace("cat__", "")
    if "days_since_program_start" in leader:
        T.note(
            "<strong>Interpret with care.</strong> The dominant feature is "
            "<code>days_since_program_start</code> — a clock, not a mechanism. The model is "
            "largely learning &ldquo;later launches succeed&rdquo;, which is true, "
            "unsurprising, and will not generalise to a new vehicle. The engineering features "
            "underneath it (reuse count, turnaround, landing type) carry far less weight.",
            caveat=True,
        )


def _track_record(track: dict) -> None:
    summary = Q.prediction_log_summary()
    T.section(
        "Live track record",
        eyebrow="Out-of-sample",
        body="Predictions are written before the launch and graded after it. This is the only "
        "genuinely out-of-sample evidence here — a re-run of a train/test split is not.",
    )

    n_scored = int(track.get("n_scored") or 0)
    c = st.columns(3, gap="small")
    c[0].metric("Predictions logged", f"{int(summary.get('n_total') or 0):,}")
    c[1].metric("Graded so far", f"{n_scored:,}")
    c[2].metric(
        "Rolling Brier (last 40)",
        f"{track['brier_rolling_40']:.3f}" if track.get("brier_rolling_40") else "—",
    )

    calib = track.get("calibration") or []
    if calib:
        t = T.tokens()
        cdf = pd.DataFrame(calib)
        fig = px.scatter(cdf, x="mean_predicted", y="observed_rate", size="n")
        fig.update_traces(
            marker={"color": t["categorical"][0]},
            hovertemplate="predicted %{x:.2f} → observed %{y:.2f}<extra></extra>",
        )
        fig.add_shape(
            type="line",
            x0=0,
            y0=0,
            x1=1,
            y1=1,
            line={"dash": "dot", "color": t["ink_muted"], "width": 1},
        )
        T.style(
            fig, height=320, x_title="Predicted probability", y_title="Observed rate", legend=False
        )
        T.chart(fig, cdf, key="md_calib")
    else:
        first = summary.get("first_predicted_at")
        st.info(
            "Nothing graded yet — the log was first written "
            f"{pd.Timestamp(first).date() if pd.notna(first) else 'recently'} and fills in as "
            "logged launches actually fly. Until then there is no out-of-sample claim to make, "
            "and this page does not make one."
        )
