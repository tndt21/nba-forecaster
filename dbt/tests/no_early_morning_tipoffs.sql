-- A tipoff before 9 a.m. in New York is a sign ESPN mixed up morning and evening.
select game_key, tipoff_at
from {{ ref('fct_game') }}
where hour(tipoff_at at time zone 'America/New_York') < 9
