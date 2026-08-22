{{ config(materialized='table') }}

-- Model-ready feature table (Phase 4). LEAKAGE RULES enforced here:
--   * Every feature is knowable BEFORE liftoff. fail_reason is excluded.
--   * booster_flight_seq is the count AS OF that flight, not lifetime total.
--   * launches_last_90d counts only PRIOR launches (strict inequality).
-- The training pipeline still fits encoders/imputers inside CV folds; this mart
-- only provides raw, pre-liftoff-safe columns.

with base as (
    select
        f.launch_id,
        f.launched_at,
        f.booster_flight_seq,
        f.calc_turnaround_days                                   as days_since_prev_flight,
        f.orbit_key,
        o.orbit_abbrev,
        f.pad_key,
        p.pad_name,
        f.landing_type,
        f.landing_attempted,
        f.landing_success,
        f.is_completed,
        -- Booster block, e.g. "Block 5", from the configuration string.
        nullif(regexp_replace(f.rocket_config, '.*(Block\s*\d+).*', '\1'), f.rocket_config)
                                                                 as booster_block,
        w.payload_mass_kg
    from {{ ref('fct_launch') }} f
    left join {{ ref('dim_orbit') }}     o using (orbit_key)
    left join {{ ref('dim_launchpad') }} p using (pad_key)
    left join {{ ref('stg_wikipedia__payload_mass') }} w
           on w.launch_date = f.launched_at::date
),

program as (
    select min(launched_at) as program_start from {{ ref('fct_launch') }}
),

enriched as (
    select
        b.*,
        extract(day from b.launched_at - pr.program_start)::int  as days_since_program_start,
        (
            select count(*)
            from {{ ref('fct_launch') }} prior
            where prior.launched_at <  b.launched_at            -- strictly before: no leakage
              and prior.launched_at >= b.launched_at - interval '90 days'
        )                                                        as launches_last_90d
    from base b
    cross join program pr
)

select
    launch_id,
    launched_at,
    booster_flight_seq,
    days_since_prev_flight,
    payload_mass_kg,
    orbit_abbrev,
    pad_name,
    landing_type,
    booster_block,
    days_since_program_start,
    launches_last_90d,
    landing_attempted,
    landing_success,
    is_completed
from enriched
