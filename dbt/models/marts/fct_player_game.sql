select
    b.* exclude (espn_player_id, player_name, season, game_date),
    g.league,
    g.season,
    g.game_date
from {{ ref('stg_player_box') }} as b
inner join {{ ref('fct_game') }} as g using (game_key)
where g.status = 'final'
