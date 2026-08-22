{{ config(materialized='table') }}

-- One row per booster (current state). History is captured separately by
-- snapshots/booster_status_snapshot.sql (SCD Type 2).

with flights as (
    select
        f.booster_serial,
        f.launched_at,
        f.landing_success,
        l.rocket_config
    from {{ ref('int_booster_flights') }} f
    join {{ ref('stg_ll2__launches') }} l using (launch_id)
    where f.booster_serial is not null
),

agg as (
    select
        booster_serial,
        count(*)                                          as total_flights,
        min(launched_at)                                  as first_flight_at,
        max(launched_at)                                  as last_flight_at,
        count(*) filter (where landing_success)           as successful_landings,
        -- Derive block version from the configuration string, e.g. "Falcon 9 Block 5".
        max(nullif(regexp_replace(rocket_config, '.*Block\s*', ''), rocket_config)) as block_version
    from flights
    group by booster_serial
)

select
    {{ dbt_utils.generate_surrogate_key(['booster_serial']) }} as booster_key,
    booster_serial,
    total_flights,
    successful_landings,
    first_flight_at,
    last_flight_at,
    coalesce('Block ' || block_version, 'Unknown')             as block_version,
    case
        when last_flight_at < now() - interval '18 months' then 'inactive'
        else 'active'
    end                                                        as status
from agg
