{{ config(materialized='table') }}

-- Q1/Q2 answers: monthly cadence, reflight share, turnaround, landing success.

select
    date_trunc('month', launched_at)::date                             as month,
    count(*)                                                           as launches,
    count(*) filter (where booster_flight_seq > 1)                     as reflights,
    round(avg(calc_turnaround_days) filter (where booster_flight_seq > 1), 1)
                                                                       as avg_turnaround_days,
    round(
        100.0 * count(*) filter (where landing_success)
        / nullif(count(*) filter (where landing_attempted), 0),
        2
    )                                                                  as landing_success_pct
from {{ ref('fct_launch') }}
where is_completed
group by 1
order by 1
