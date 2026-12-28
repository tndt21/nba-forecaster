-- Every "as of" date must be before the game itself.
select game_key
from {{ ref('game_features') }}
where home_form_as_of >= game_date
    or away_form_as_of >= game_date
    or injury_report_at >= tipoff_at
