-- LL2's reported turnaround vs our computed turnaround should agree within a
-- couple of days. Disagreements are surfaced (and documented) rather than hidden,
-- so this warns rather than failing the build.
{{ config(severity='warn') }}
select
    launch_id,
    api_turnaround_days,
    calc_turnaround_days
from {{ ref('int_booster_flights') }}
where api_turnaround_days is not null
  and calc_turnaround_days is not null
  and abs(api_turnaround_days - calc_turnaround_days) > 2
