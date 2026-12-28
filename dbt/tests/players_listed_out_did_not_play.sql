-- If the ids were matched wrongly, "Out" players would show up in the box score.
select out_but_played
from (
    select avg(cast(coalesce(p.played, false) as integer)) as out_but_played
    from {{ ref('int_injury_pregame') }} as i
    inner join {{ ref('fct_game') }} as g using (game_key)
    left join {{ ref('fct_player_game') }} as p using (game_key, player_key)
    where i.status = 'Out' and g.status = 'final' and i.player_key is not null
)
where out_but_played > 0.01
