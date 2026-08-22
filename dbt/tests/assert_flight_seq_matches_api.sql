-- Our computed per-booster flight sequence (row_number over NET) should match
-- LL2's launcher_flight_number. Divergence means a missing or out-of-order flight
-- (expected for boosters that also flew non-Falcon-filtered missions); warn only.
{{ config(severity='warn') }}
select
    launch_id,
    booster_serial,
    booster_flight_seq,
    api_flight_number
from {{ ref('int_booster_flights') }}
where api_flight_number is not null
  and booster_flight_seq <> api_flight_number
