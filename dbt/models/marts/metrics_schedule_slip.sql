{{ config(materialized='table') }}

-- Schedule-slip analytics (guide §0.4). How far did each launch move between its
-- first announced NET and its final NET? This is operational analytics — a
-- genuinely under-explored angle vs the usual ML-only capstone.
--
-- Requires >1 weekly observation to see movement, so slip fills in over time.

with hist as (
    select * from {{ ref('stg_ll2__net_history') }}
),

per_launch as (
    select
        launch_id,
        count(*)                                               as net_revisions,
        min(net)                                               as first_announced_net,
        max(first_observed_at)                                 as last_seen_at,
        -- The most recently observed NET is the current best estimate / actual.
        (array_agg(net order by first_observed_at desc))[1]    as final_net
    from hist
    group by launch_id
)

select
    p.launch_id,
    f.launch_name,
    f.pad_key,
    f.provider_name,
    p.net_revisions,
    p.first_announced_net,
    p.final_net,
    -- Positive = launch slipped later; negative = pulled earlier.
    extract(day from p.final_net - p.first_announced_net)::numeric as slip_days,
    f.is_completed
from per_launch p
left join {{ ref('fct_launch') }} f using (launch_id)
