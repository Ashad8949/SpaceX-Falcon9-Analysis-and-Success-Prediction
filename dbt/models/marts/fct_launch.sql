{{ config(materialized='table') }}

-- Grain: one row per launch (launch_id). Booster/landing fields joined from the
-- per-flight intermediate model; a launch with no recoverable stage keeps NULLs.
--
-- Falcon Heavy flies multiple cores, so int_booster_flights has >1 row per launch.
-- To hold the launch grain we pick ONE representative core per launch: prefer a
-- core that attempted a landing, then the most-flown, deterministically. Per-core
-- detail lives in int_booster_flights for anyone who needs booster grain.

with one_booster_per_launch as (
    select *
    from (
        select
            b.*,
            row_number() over (
                partition by b.launch_id
                order by
                    (b.landing_attempted is true) desc,
                    b.booster_flight_seq desc nulls last,
                    b.stage_id
            ) as rn
        from {{ ref('int_booster_flights') }} b
    ) ranked
    where rn = 1
)

select
    l.launch_id,
    l.launch_name,
    l.launched_at,
    l.launched_at::date                                            as launch_date_key,
    {{ dbt_utils.generate_surrogate_key(['l.pad_name']) }}         as pad_key,
    {{ dbt_utils.generate_surrogate_key(['l.orbit_abbrev']) }}     as orbit_key,
    {{ dbt_utils.generate_surrogate_key(['b.booster_serial']) }}   as booster_key,
    l.provider_name,
    l.rocket_config,
    l.orbit_abbrev,
    l.orbit_name,
    l.mission_type,
    l.mission_description,
    l.launch_cost_usd,
    l.launch_status,
    l.weather_probability_pct,
    l.fail_reason,
    b.booster_serial,
    b.booster_flight_seq,
    b.reused,
    b.landing_attempted,
    b.landing_success,
    b.landing_type,
    b.landing_location,
    {{ landing_outcome('b.landing_attempted', 'b.landing_success', 'b.landing_type') }} as landing_outcome,
    b.api_turnaround_days,
    b.calc_turnaround_days,
    case
        when l.launch_status in ('Success', 'Failure', 'Partial Failure') then true
        else false
    end as is_completed
from {{ ref('stg_ll2__launches') }} l
left join one_booster_per_launch b using (launch_id)
