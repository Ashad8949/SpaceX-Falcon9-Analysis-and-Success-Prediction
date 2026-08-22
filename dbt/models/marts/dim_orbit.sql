{{ config(materialized='table') }}

select
    {{ dbt_utils.generate_surrogate_key(['orbit_abbrev']) }} as orbit_key,
    orbit_abbrev,
    max(orbit_name) as orbit_name,
    count(*)        as launches
from {{ ref('stg_ll2__launches') }}
where orbit_abbrev is not null
group by orbit_abbrev
