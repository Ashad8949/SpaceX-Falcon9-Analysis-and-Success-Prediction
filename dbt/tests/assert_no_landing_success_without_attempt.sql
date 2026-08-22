-- A landing cannot succeed if none was attempted. Any row here is a bug.
select launch_id
from {{ ref('fct_launch') }}
where landing_success = true
  and coalesce(landing_attempted, false) = false
