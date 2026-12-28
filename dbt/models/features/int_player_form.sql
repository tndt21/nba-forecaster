-- Each player's usual output AFTER each game played, over their last 20 games played.
select
    player_key,
    team_key,
    game_date,
    avg(game_score) over last_20 as game_score_20,
    avg(minutes) over last_20 as minutes_20
from {{ ref('fct_player_game') }}
where played
window last_20 as (partition by player_key order by game_date, game_key rows 19 preceding)
-- ESPN has one player in two games on one day (Shawn Marion, 2007-12-19). Keep one row per day.
qualify row_number() over (partition by player_key, game_date order by game_key desc) = 1
