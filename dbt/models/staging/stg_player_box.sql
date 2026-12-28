select
    {{ league_key('game_id') }} as game_key,
    {{ league_key('team_id') }} as team_key,
    {{ league_key('athlete_id') }} as player_key,
    athlete_id as espn_player_id,
    season,
    game_date,
    trim(athlete_display_name) as player_name,
    athlete_position_abbreviation as position,
    coalesce(minutes, 0) as minutes,
    coalesce(minutes, 0) > 0 as played,
    coalesce(starter, false) as started,
    points,
    rebounds,
    assists,
    steals,
    blocks,
    turnovers,
    -- Missing before 2008-09, and for players who sat.
    case when coalesce(minutes, 0) > 0 then try_cast(plus_minus as integer) end as plus_minus,
    -- John Hollinger's Game Score: one number for a player's box score.
    points + 0.4 * field_goals_made - 0.7 * field_goals_attempted
        - 0.4 * (free_throws_attempted - free_throws_made)
        + 0.7 * offensive_rebounds + 0.3 * defensive_rebounds
        + steals + 0.7 * assists + 0.7 * blocks - 0.4 * fouls - turnovers as game_score
from {{ source('raw', 'player_box') }}
-- 34 rows are placeholders with no player, no minutes and no points.
where athlete_id is not null
