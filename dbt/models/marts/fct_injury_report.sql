-- One row per player, game and published version of the report. Rows with no player mean the team
-- had not sent its list yet. Games are matched on date and teams. That works before tipoff too,
-- and it avoids the published crosswalk, which points four rescheduled games at the wrong id.
select distinct on (g.game_key, i.reported_at, t.team_key, i.player_name)
    g.game_key,
    g.season,
    g.game_date,
    g.tipoff_at,
    t.team_key,
    b.player_key,
    i.player_name,
    i.nba_player_id,
    b.match_method,
    i.reported_at,
    i.reported_at < g.tipoff_at as is_before_tipoff,
    i.status,
    i.reason,
    i.is_not_submitted
from {{ ref('stg_injury_report') }} as i
inner join {{ ref('dim_team') }} as h on h.abbreviation = i.home_team_abbr
inner join {{ ref('dim_team') }} as a on a.abbreviation = i.away_team_abbr
inner join {{ ref('fct_game') }} as g
    on g.game_date = i.game_date and g.home_team_key = h.team_key and g.away_team_key = a.team_key
inner join {{ ref('dim_team') }} as t on t.nba_team_id = i.nba_team_id
left join {{ ref('bridge_injury_player') }} as b
    on b.season = i.season and b.nba_team_id = i.nba_team_id and b.player_name = i.player_name
    and b.nba_player_id is not distinct from i.nba_player_id
order by g.game_key, i.reported_at, t.team_key, i.player_name, i.status nulls last
