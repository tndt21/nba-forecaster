select game_key
from {{ ref('fct_team_game') }}
group by 1
having count(*) <> 2 or count(*) filter (where is_home) <> 1 or count(distinct team_key) <> 2
