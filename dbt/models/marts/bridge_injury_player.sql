-- The injury report names players by NBA id or not at all. Find each one's ESPN id, trying the
-- surest method first. A name only counts when exactly one player fits it.
with listed as (
    select
        i.season, i.nba_team_id, i.nba_player_id, i.player_name,
        any_value(coalesce(x.espn_name_key, i.name_key)) as name_key,
        any_value(t.team_key) as team_key,
        count(distinct i.game_date) as game_days
    from {{ ref('stg_injury_report') }} as i
    inner join {{ ref('dim_team') }} as t using (nba_team_id)
    left join {{ ref('player_aliases') }} as x on x.report_name_key = i.name_key
    where i.player_name is not null
    group by all
),

ids as (
    select x.nba_player_id, x.season, x.team_key, x.player_key, p.games_played
    from {{ ref('stg_player_ids') }} as x
    inner join {{ ref('dim_player') }} as p using (player_key)
),

by_id as (
    select
        l.season, l.nba_team_id, l.nba_player_id, l.player_name,
        arg_max(
            ids.player_key,
            {'team': ids.team_key = l.team_key and ids.season = l.season, 'games': ids.games_played}
        ) as player_key
    from listed as l
    inner join ids using (nba_player_id)
    group by all
),

roster_names as (
    select b.season, b.team_key, p.name_key, any_value(b.player_key) as player_key
    from {{ ref('stg_player_box') }} as b
    inner join {{ ref('dim_player') }} as p using (player_key)
    group by all
    having count(distinct b.player_key) = 1
),

league_names as (
    select name_key, any_value(player_key) as player_key
    from {{ ref('dim_player') }}
    group by all
    having count(*) = 1
)

select
    l.season,
    l.nba_team_id,
    l.nba_player_id,
    l.player_name,
    l.team_key,
    l.game_days,
    coalesce(i.player_key, r.player_key, n.player_key) as player_key,
    case
        when i.player_key is not null then 'nba_id'
        when r.player_key is not null then 'name_and_team'
        when n.player_key is not null then 'name_only'
        else 'unmatched'
    end as match_method
from listed as l
left join by_id as i
    on i.season = l.season and i.nba_team_id = l.nba_team_id
    and i.nba_player_id = l.nba_player_id and i.player_name = l.player_name
left join roster_names as r
    on r.season = l.season and r.team_key = l.team_key and r.name_key = l.name_key
left join league_names as n on n.name_key = l.name_key
