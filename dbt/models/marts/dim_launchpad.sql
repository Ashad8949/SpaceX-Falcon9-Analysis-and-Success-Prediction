{{ config(materialized='table') }}

select
    {{ dbt_utils.generate_surrogate_key(['pad_name']) }} as pad_key,
    pad_name,
    max(pad_location)  as pad_location,
    max(pad_latitude)  as pad_latitude,
    max(pad_longitude) as pad_longitude,
    count(*)           as launches
from {{ ref('stg_ll2__launches') }}
where pad_name is not null
group by pad_name
