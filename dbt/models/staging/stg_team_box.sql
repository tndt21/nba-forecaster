select
    {{ league_key('game_id') }} as game_key,
    {{ league_key('team_id') }} as team_key,
    team_score as points,
    field_goals_made,
    field_goals_attempted,
    three_point_field_goals_made as threes_made,
    three_point_field_goals_attempted as threes_attempted,
    free_throws_made,
    free_throws_attempted,
    offensive_rebounds,
    defensive_rebounds,
    assists,
    steals,
    blocks,
    -- Player turnovers. The team totals change meaning between seasons in this feed.
    turnovers,
    fouls,
    field_goals_attempted + 0.44 * free_throws_attempted - offensive_rebounds + turnovers as possessions
from {{ source('raw', 'team_box') }}
