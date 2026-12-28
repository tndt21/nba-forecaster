-- Two rows per game, one from each side. Box score columns are empty for games not played yet and
-- for 14 finished games that ESPN has no box score for.
with sides as (
    select
        game_key, league, season, game_type, game_date, tipoff_at, status, is_neutral_site,
        home_team_key as team_key, away_team_key as opponent_key, true as is_home,
        home_score as points, away_score as opponent_points
    from {{ ref('fct_game') }}
    union all
    select
        game_key, league, season, game_type, game_date, tipoff_at, status, is_neutral_site,
        away_team_key, home_team_key, false,
        away_score, home_score
    from {{ ref('fct_game') }}
)

select
    s.*,
    s.points > s.opponent_points as won,
    -- Both teams have about the same number of possessions, so use the average of the two counts.
    (t.possessions + o.possessions) / 2 as possessions,
    t.* exclude (game_key, team_key, points, possessions),
    o.field_goals_made as opponent_field_goals_made,
    o.field_goals_attempted as opponent_field_goals_attempted,
    o.threes_made as opponent_threes_made,
    o.free_throws_attempted as opponent_free_throws_attempted,
    o.offensive_rebounds as opponent_offensive_rebounds,
    o.defensive_rebounds as opponent_defensive_rebounds,
    o.turnovers as opponent_turnovers
from sides as s
left join {{ ref('stg_team_box') }} as t on t.game_key = s.game_key and t.team_key = s.team_key
left join {{ ref('stg_team_box') }} as o on o.game_key = s.game_key and o.team_key = s.opponent_key
