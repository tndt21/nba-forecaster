select coalesce(g.game_key, f.game_key) as game_key
from {{ ref('fct_game') }} as g
full join {{ ref('game_features') }} as f using (game_key)
where g.game_key is null or f.game_key is null
