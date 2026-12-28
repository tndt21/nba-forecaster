select
    season,
    cast(nba_player_id as bigint) as nba_player_id,
    {{ league_key('espn_team_id') }} as team_key,
    {{ league_key('espn_athlete_id') }} as player_key
from {{ source('raw', 'player_crosswalk') }}
where nba_player_id is not null and espn_athlete_id is not null
