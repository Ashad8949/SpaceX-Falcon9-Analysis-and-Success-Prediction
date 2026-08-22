{% snapshot booster_status_snapshot %}
{{
    config(
        target_schema='snapshots',
        unique_key='booster_serial',
        strategy='check',
        check_cols=['total_flights', 'status', 'block_version']
    )
}}

-- SCD Type 2 history for boosters. Run `dbt snapshot` BEFORE `dbt build` so each
-- run records history against the PRIOR state. This is what lets the ML layer
-- ask "how many flights had this booster logged AT THE TIME of that launch"
-- without leaking future information.
select
    booster_serial,
    total_flights,
    status,
    block_version
from {{ ref('dim_booster') }}

{% endsnapshot %}
