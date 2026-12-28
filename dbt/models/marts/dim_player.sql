with nba_ids as (
    -- A few players have two ESPN ids. Each ESPN id still has one NBA id.
    select player_key, max(nba_player_id) as nba_player_id
    from {{ ref('stg_player_ids') }}
    group by 1
)

select
    p.player_key,
    'nba' as league,
    p.espn_player_id,
    n.nba_player_id,
    p.player_name,
    {{ name_key('p.player_name') }} as name_key,
    p.position,
    p.first_season,
    p.last_season,
    p.games_played
from (
    select
        player_key,
        any_value(espn_player_id) as espn_player_id,
        arg_max(player_name, game_date) as player_name,
        arg_max(position, game_date) as position,
        min(season) as first_season,
        max(season) as last_season,
        count(*) filter (where played) as games_played
    from {{ ref('stg_player_box') }}
    group by 1
) as p
left join nba_ids as n using (player_key)
