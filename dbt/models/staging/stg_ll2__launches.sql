-- One row per launch, JSON flattened to typed columns.
-- Field paths verified against a live mode=detailed response.

with source as (
    select * from {{ source('ll2', 'launches') }}
),

flattened as (
    select
        launch_id,
        payload ->> 'name'                                          as launch_name,
        (payload ->> 'net')::timestamptz                            as launched_at,
        payload -> 'status'  ->> 'abbrev'                           as launch_status,
        payload -> 'rocket'  -> 'configuration' ->> 'full_name'     as rocket_config,
        payload -> 'launch_service_provider' ->> 'name'             as provider_name,
        payload -> 'pad'     ->> 'name'                             as pad_name,
        payload -> 'pad'     -> 'location' ->> 'name'               as pad_location,
        nullif(payload -> 'pad' ->> 'latitude',  '')::numeric       as pad_latitude,
        nullif(payload -> 'pad' ->> 'longitude', '')::numeric       as pad_longitude,
        payload -> 'mission' -> 'orbit' ->> 'abbrev'                as orbit_abbrev,
        payload -> 'mission' -> 'orbit' ->> 'name'                  as orbit_name,
        payload -> 'mission' ->> 'type'                             as mission_type,
        payload -> 'mission' ->> 'description'                      as mission_description,
        -- LL2 publishes a list price per vehicle CONFIGURATION, not per
        -- payload. It is a real published figure, unlike the modelled numbers
        -- in assumptions.yml, but it prices the whole launch.
        nullif(payload -> 'rocket' -> 'configuration' ->> 'launch_cost', '')::numeric
                                                                    as launch_cost_usd,
        nullif(payload ->> 'probability', '')::int                  as weather_probability_pct,
        payload ->> 'holdreason'                                    as hold_reason,
        payload ->> 'failreason'                                    as fail_reason,
        payload -> 'rocket'  -> 'launcher_stage'                    as launcher_stages,
        ingested_at
    from source
)

select *
from flattened
-- Drop this predicate if you widen to the global launch market (guide §0.3).
where rocket_config ilike '%Falcon%'
