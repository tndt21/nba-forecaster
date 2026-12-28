select f.game_key, f.points, b.points as box_points
from {{ ref('fct_team_game') }} as f
inner join {{ ref('stg_team_box') }} as b using (game_key, team_key)
where f.status = 'final' and f.points <> b.points
