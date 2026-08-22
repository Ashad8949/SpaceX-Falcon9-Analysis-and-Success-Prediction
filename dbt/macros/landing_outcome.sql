{#
  Categorize a first-stage landing into a single readable outcome, combining the
  attempt flag, success flag, and landing type (RTLS / ASDS / Ocean).

  Usage:  {{ landing_outcome('landing_attempted', 'landing_success', 'landing_type') }}
#}
{% macro landing_outcome(attempted, success, landing_type) %}
case
    when {{ attempted }} is null or {{ attempted }} = false then 'No attempt'
    when {{ success }} is null                              then 'Attempt (unknown)'
    when {{ success }} = true and {{ landing_type }} = 'RTLS' then 'Success (RTLS)'
    when {{ success }} = true and {{ landing_type }} = 'ASDS' then 'Success (ASDS)'
    when {{ success }} = true                                 then 'Success (other)'
    else 'Failure'
end
{% endmacro %}
