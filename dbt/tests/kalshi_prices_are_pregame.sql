select o.game_key
from {{ ref('fct_odds') }} as o
inner join {{ ref('fct_game') }} as g using (game_key)
where o.venue = 'kalshi'
    and (o.quoted_at > g.tipoff_at or o.bid >= o.ask or o.bid <= 0 or o.ask >= 1)
