{{ config(materialized='table') }}

-- Q5 (MODELED estimate). This mart emits only the PHYSICAL drivers of launch
-- economics — cadence and reuse. The dollar conversion (cost-per-kg) is applied
-- downstream in the dashboard from assumptions.yml, so every monetary figure has
-- a single, visible, versioned source of assumptions. Nothing here asserts a
-- SpaceX internal cost.

with per_quarter as (
    select
        date_trunc('quarter', launched_at)::date            as quarter,
        count(*)                                            as launches,
        count(*) filter (where booster_flight_seq > 1)      as reflights,
        count(*) filter (where landing_success)             as recovered_boosters
    from {{ ref('fct_launch') }}
    where is_completed
    group by 1
)

select
    quarter,
    launches,
    reflights,
    recovered_boosters,
    -- Cumulative reflights ~ number of new first stages NOT built. The dashboard
    -- multiplies this by the modeled first-stage cost from assumptions.yml.
    sum(reflights) over (order by quarter)                  as cumulative_reflights,
    round(100.0 * reflights / nullif(launches, 0), 1)       as reflight_share_pct
from per_quarter
order by quarter
