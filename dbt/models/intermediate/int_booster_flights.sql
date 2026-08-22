-- One row per booster per flight. This model is why the star schema beats the
-- original flat CSV: turnaround analysis is impossible without it.
--
-- Deliberate redundancy for a data-quality check: api_turnaround_days (what LL2
-- reports) vs calc_turnaround_days (what we compute from consecutive NETs).
-- A singular test asserts they agree within tolerance.

with launches as (
    select * from {{ ref('stg_ll2__launches') }}
),

stages as (
    select
        l.launch_id,
        l.launched_at,
        stage ->> 'id'                                          as stage_id,
        stage -> 'launcher' ->> 'serial_number'                 as booster_serial,
        (stage -> 'launcher' ->> 'flight_proven')::boolean      as flight_proven,
        -- LL2 has no `previous_flights`; the per-booster sequence is here:
        (stage ->> 'launcher_flight_number')::int               as api_flight_number,
        (stage ->> 'reused')::boolean                           as reused,
        (stage ->> 'turn_around_time_days')::numeric            as api_turnaround_days,
        (stage -> 'landing' ->> 'attempt')::boolean             as landing_attempted,
        (stage -> 'landing' ->> 'success')::boolean             as landing_success,
        stage -> 'landing' -> 'type'     ->> 'abbrev'           as landing_type,
        stage -> 'landing' -> 'location' ->> 'abbrev'           as landing_location
    from launches l,
         lateral jsonb_array_elements(coalesce(l.launcher_stages, '[]'::jsonb)) as stage
),

with_derived as (
    select
        *,
        row_number() over (partition by booster_serial order by launched_at)      as booster_flight_seq,
        lag(launched_at) over (partition by booster_serial order by launched_at)  as prev_flight_at
    from stages
    where booster_serial is not null
)

select
    *,
    extract(day from launched_at - prev_flight_at)::numeric as calc_turnaround_days
from with_derived
