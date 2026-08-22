"""Cached data access for the dashboard.

Two sources, deliberately separated:

* **Metrics marts** (``metrics_*``) are the *published* numbers — the ones dbt
  tests and the ones quoted in the README. Headline KPIs read from here so the
  dashboard cannot silently disagree with the warehouse.
* **``fct_launch``** is read directly for anything the user slices. That is what
  a star schema is for; re-deriving mart logic in Python would fork the
  definitions.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

from src.ingest.db import engine

ROOT = Path(__file__).resolve().parents[1]
TTL = 3600

# Grouped rocket families. rocket_config is the detailed variant
# ("Falcon 9 Block 5"); the family is what people filter by.
#
# starts_with() rather than LIKE on purpose: a '%' inside the SQL string is
# taken for a parameter placeholder on the way to the driver and blows up the
# read. Same reason the 'unknown' booster filters below avoid ILIKE.
_FAMILY = """
    case
        when starts_with(rocket_config, 'Falcon Heavy') then 'Falcon Heavy'
        when rocket_config = 'Falcon 1'                 then 'Falcon 1'
        else 'Falcon 9'
    end
"""


# Nullable booleans arrive from psycopg as object dtype because of the NULLs.
# Left alone they poison arithmetic downstream — `~series` becomes integer
# negation rather than logical not, which silently produces negative counts.
_BOOL_COLS = ("landing_attempted", "landing_success", "reused", "is_completed")


def _read(sql: str, dates: list[str] | None = None) -> pd.DataFrame:
    df = pd.read_sql(sql, engine, parse_dates=dates)
    for col in _BOOL_COLS:
        if col in df.columns:
            df[col] = df[col].astype("boolean")
    return df


# --------------------------------------------------------------------------- #
# Sliceable fact
# --------------------------------------------------------------------------- #


@st.cache_data(ttl=TTL, show_spinner=False)
def launches() -> pd.DataFrame:
    """One row per completed launch, at the grain the filters operate on."""
    return _read(
        f"""
        select
            launch_id, launch_name, launched_at,
            {_FAMILY}          as family,
            rocket_config, launch_status, booster_serial, booster_flight_seq,
            reused, landing_attempted, landing_success, landing_outcome,
            landing_type, calc_turnaround_days
        from analytics_marts.fct_launch
        where is_completed
        order by launched_at
        """,
        dates=["launched_at"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def missions() -> pd.DataFrame:
    """Launch-level mission detail: destination, customer, and list price.

    `launch_cost_usd` is LL2's published price for the vehicle CONFIGURATION,
    not a per-payload cost. It is a real published figure — unlike the modelled
    numbers in assumptions.yml — but it prices the whole launch.

    Internal vs external is derived from the mission text: SpaceX flying its own
    Starlink satellites is the company as its own customer, and that split is
    the point of the analysis it feeds.
    """
    return _read(
        """
        select
            launch_id, launch_name, launched_at, rocket_config,
            orbit_abbrev, orbit_name, mission_type, mission_description,
            launch_cost_usd, landing_outcome,
            case
                when strpos(lower(launch_name), 'starlink') > 0
                  or strpos(lower(coalesce(mission_description, '')), 'starlink') > 0
                    then 'Starlink (internal)'
                else 'External customer'
            end as customer
        from analytics_marts.fct_launch
        where is_completed
        order by launched_at
        """,
        dates=["launched_at"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def customer_mix() -> pd.DataFrame:
    """Annual split between SpaceX's own payloads and paying customers."""
    df = _read(
        """
        select
            date_trunc('year', launched_at)::date                as year,
            count(*)                                             as launches,
            count(*) filter (
                where strpos(lower(launch_name), 'starlink') > 0
                   or strpos(lower(coalesce(mission_description, '')), 'starlink') > 0
            )                                                    as internal,
            sum(launch_cost_usd)                                 as list_value_usd
        from analytics_marts.fct_launch
        where is_completed
        group by 1
        order by 1
        """,
        dates=["year"],
    )
    if df.empty:
        return df
    df["external"] = df["launches"] - df["internal"]
    df["internal_pct"] = (100 * df["internal"] / df["launches"]).round(1)
    return df


@st.cache_data(ttl=TTL, show_spinner=False)
def launch_sites() -> pd.DataFrame:
    """One row per physical launch site, with coordinates, for the map.

    Pads with no coordinate are dropped rather than plotted at (0, 0) — the
    Gulf of Guinea is a classic null-island artefact and it would be the most
    prominent mark on the map.
    """
    df = _read(
        """
        select
            s.pad_name,
            s.pad_location,
            s.pad_latitude                                        as lat,
            s.pad_longitude                                       as lon,
            count(*)                                              as launches,
            count(*) filter (where f.landing_attempted)           as attempts,
            count(*) filter (where f.landing_success)             as recoveries,
            count(*) filter (where f.booster_flight_seq > 1)      as reflights,
            count(distinct f.rocket_config)                       as vehicles,
            count(distinct f.booster_serial)                      as boosters,
            min(s.launched_at)::date                              as first_launch,
            max(s.launched_at)::date                              as last_launch
        from analytics_staging.stg_ll2__launches s
        join analytics_marts.fct_launch f using (launch_id)
        where f.is_completed
          and s.pad_latitude is not null and s.pad_longitude is not null
          and s.pad_name <> 'Unknown Pad'
        group by 1, 2, 3, 4
        order by launches desc
        """,
        dates=["first_launch", "last_launch"],
    )
    if df.empty:
        return df
    df["recovery_rate_pct"] = (100 * df["recoveries"] / df["attempts"].replace(0, pd.NA)).round(1)
    df["status"] = df["last_launch"].apply(
        lambda d: "Active" if (pd.Timestamp.now() - pd.Timestamp(d)).days <= 365 else "Retired"
    )
    return df


@st.cache_data(ttl=TTL, show_spinner=False)
def site_upcoming() -> pd.DataFrame:
    """Pending predicted launches per pad — the forward view for the map popup."""
    return _read(
        """
        select s.pad_name, count(*) as upcoming
        from ml.prediction_log p
        join analytics_staging.stg_ll2__launches s using (launch_id)
        where p.actual_outcome is null and s.pad_name <> 'Unknown Pad'
        group by 1
        """
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def pads() -> pd.DataFrame:
    """Launch counts per pad, joined back to the fact for the family filter."""
    return _read(
        f"""
        select
            s.pad_name, s.pad_location,
            {_FAMILY.replace("rocket_config", "s.rocket_config")} as family,
            date_trunc('year', s.launched_at)::date               as year,
            count(*)                                              as launches
        from analytics_staging.stg_ll2__launches s
        join analytics_marts.fct_launch f using (launch_id)
        where f.is_completed and s.pad_name <> 'Unknown Pad'
        group by 1, 2, 3, 4
        """,
        dates=["year"],
    )


# --------------------------------------------------------------------------- #
# Published metrics marts
# --------------------------------------------------------------------------- #


@st.cache_data(ttl=TTL, show_spinner=False)
def monthly() -> pd.DataFrame:
    return _read(
        "select * from analytics_marts.metrics_reusability_monthly order by month",
        dates=["month"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def economics() -> pd.DataFrame:
    return _read(
        "select * from analytics_marts.metrics_launch_economics order by quarter",
        dates=["quarter"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def schedule_slip() -> pd.DataFrame:
    return _read(
        """
        select launch_name, provider_name, net_revisions,
               first_announced_net, final_net, slip_days
        from analytics_marts.metrics_schedule_slip
        where slip_days is not null and net_revisions > 1
        order by abs(slip_days) desc
        """,
        dates=["first_announced_net", "final_net"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def boosters() -> pd.DataFrame:
    """Fleet roster. 'Unknown' serials are an unresolved-identity bucket in the
    upstream API, not a real booster, so they never enter a per-booster view."""
    return _read(
        """
        select booster_serial, total_flights, successful_landings,
               block_version, status, first_flight_at, last_flight_at
        from analytics_marts.dim_booster
        where not starts_with(lower(booster_serial), 'unknown')
        order by total_flights desc
        """,
        dates=["first_flight_at", "last_flight_at"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def unresolved_booster_flights() -> int:
    """Flights the API could not attribute to a serial — a stated data gap."""
    df = _read(
        """
        select coalesce(sum(total_flights), 0) as n
        from analytics_marts.dim_booster
        where starts_with(lower(booster_serial), 'unknown')
        """
    )
    return int(df["n"].iloc[0])


# --------------------------------------------------------------------------- #
# Model layer
# --------------------------------------------------------------------------- #


@st.cache_data(ttl=TTL, show_spinner=False)
def feature_importance() -> pd.DataFrame:
    return _read(
        """
        select feature, mean_abs_shap
        from ml.feature_importance
        where trained_at = (select max(trained_at) from ml.feature_importance)
          and mean_abs_shap > 0
        order by mean_abs_shap desc
        """
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def upcoming() -> pd.DataFrame:
    """Pending predictions, joined to human-readable launch context."""
    return _read(
        """
        select
            p.scheduled_net, f.launch_name, f.rocket_config,
            f.booster_serial, f.booster_flight_seq, f.landing_type,
            s.pad_name, p.p_landing_success, p.model_version
        from ml.prediction_log p
        join analytics_marts.fct_launch f using (launch_id)
        left join analytics_staging.stg_ll2__launches s using (launch_id)
        where p.actual_outcome is null
        order by p.scheduled_net
        """,
        dates=["scheduled_net"],
    )


@st.cache_data(ttl=TTL, show_spinner=False)
def prediction_log_summary() -> dict:
    df = _read(
        """
        select
            count(*)                                  as n_total,
            count(*) filter (where actual_outcome is not null) as n_scored,
            min(predicted_at)                         as first_predicted_at
        from ml.prediction_log
        """
    )
    return df.iloc[0].to_dict()


@st.cache_data(ttl=TTL, show_spinner=False)
def freshness() -> dict:
    df = _read(
        """
        select
            max(f.launched_at) filter (where f.is_completed) as last_launch,
            max(s.ingested_at)                                as last_ingest
        from analytics_marts.fct_launch f
        join analytics_staging.stg_ll2__launches s using (launch_id)
        """
    )
    return df.iloc[0].to_dict()


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #


@st.cache_data(ttl=TTL, show_spinner=False)
def assumptions() -> dict:
    path = ROOT / "assumptions.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


@st.cache_data(ttl=TTL, show_spinner=False)
def model_json(name: str) -> dict:
    path = ROOT / "models" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
