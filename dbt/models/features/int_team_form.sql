-- Each team's form AFTER each finished game. Joined later only to games on a later date.
with games as (
    select *
    from {{ ref('fct_team_game') }}
    where status = 'final'
)

select
    team_key,
    game_date,
    season,
    count(*) over season_so_far as season_games,
    avg(cast(won as integer)) over season_so_far as season_win_pct,
    100 * sum(case when possessions is not null then points - opponent_points end) over last_10
        / sum(possessions) over last_10 as net_rating_10,
    100 * sum(case when possessions is not null then points - opponent_points end) over last_30
        / sum(possessions) over last_30 as net_rating_30,
    sum(possessions) over last_30 / count(possessions) over last_30 as pace_30,
    -- Dean Oliver's four factors, ours minus theirs.
    sum(field_goals_made + 0.5 * threes_made) over last_30
        / sum(field_goals_attempted) over last_30
        - sum(opponent_field_goals_made + 0.5 * opponent_threes_made) over last_30
        / sum(opponent_field_goals_attempted) over last_30 as shooting_edge_30,
    (sum(opponent_turnovers) over last_30 - sum(turnovers) over last_30)
        / sum(possessions) over last_30 as turnover_edge_30,
    sum(offensive_rebounds) over last_30
        / sum(offensive_rebounds + opponent_defensive_rebounds) over last_30
        - sum(opponent_offensive_rebounds) over last_30
        / sum(opponent_offensive_rebounds + defensive_rebounds) over last_30 as rebound_edge_30,
    sum(free_throws_attempted) over last_30 / sum(field_goals_attempted) over last_30
        - sum(opponent_free_throws_attempted) over last_30
        / sum(opponent_field_goals_attempted) over last_30 as free_throw_edge_30
from games
window
    season_so_far as (partition by team_key, season order by game_date rows unbounded preceding),
    last_10 as (partition by team_key order by game_date rows 9 preceding),
    last_30 as (partition by team_key order by game_date rows 29 preceding)
