with seasons as (
    select home_team_key as team_key, min(season) as first_season, max(season) as last_season
    from {{ ref('stg_games') }}
    group by 1
)

select
    {{ league_key('t.espn_team_id', 't.league') }} as team_key,
    t.league,
    t.team_name,
    t.abbreviation,
    t.espn_team_id,
    t.nba_team_id,
    t.odds_team_name,
    s.first_season,
    s.last_season
from {{ ref('team_ids') }} as t
left join seasons as s on s.team_key = {{ league_key('t.espn_team_id', 't.league') }}
