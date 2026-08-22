with source as (
    select * from {{ source('ll2', 'launch_net_history') }}
)

select
    launch_id,
    net,
    status_id,
    first_observed_at,
    last_observed_at,
    -- Sequence of announced NETs for a launch, oldest first.
    row_number() over (partition by launch_id order by first_observed_at) as net_revision
from source
