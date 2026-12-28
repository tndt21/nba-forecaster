-- Rest and workload come from the schedule, so they are known before tipoff.
select
    game_key,
    team_key,
    date_diff('day', lag(game_date) over by_date, game_date) as days_since_last_game,
    count(*) over (
        partition by team_key order by game_date
        range between interval 6 days preceding and interval 1 day preceding
    ) as games_last_6_days
from {{ ref('fct_team_game') }}
window by_date as (partition by team_key order by game_date)
