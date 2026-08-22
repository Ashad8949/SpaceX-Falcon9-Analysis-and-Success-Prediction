{{ config(materialized='table') }}

-- Conformed date dimension spanning the launch history plus a forward window
-- for scheduled/upcoming launches.

with bounds as (
    select
        least(min(launched_at)::date, date '2006-01-01') as start_date,
        (max(launched_at)::date + interval '2 years')    as end_date
    from {{ ref('stg_ll2__launches') }}
),

spine as (
    select generate_series(
        (select start_date from bounds),
        (select end_date from bounds),
        interval '1 day'
    )::date as date_key
)

select
    date_key,
    extract(year    from date_key)::int as year,
    extract(quarter from date_key)::int as quarter,
    extract(month   from date_key)::int as month,
    to_char(date_key, 'Mon')            as month_name,
    extract(dow     from date_key)::int as day_of_week,
    to_char(date_key, 'Day')            as day_name
from spine
