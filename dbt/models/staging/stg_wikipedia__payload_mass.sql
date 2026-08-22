with source as (
    select * from {{ source('ll2', 'wikipedia_payload_mass') }}
)

select
    flight_no,
    launch_date,
    payload_name,
    payload_mass_kg,
    orbit,
    source_url,
    ingested_at
from source
where payload_mass_kg is not null
