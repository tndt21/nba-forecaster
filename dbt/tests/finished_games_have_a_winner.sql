select game_key
from {{ ref('fct_game') }}
where (status = 'final') <> (home_won is not null) or home_score = away_score
