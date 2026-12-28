-- The odds file carries its own scores. If they differ, the game was joined wrongly.
select g.game_key
from {{ ref('stg_odds') }} as o
inner join {{ ref('dim_team') }} as h on h.odds_team_name = o.home_team
inner join {{ ref('fct_game') }} as g on g.game_date = o.game_date and g.home_team_key = h.team_key
where g.status = 'final' and (g.home_score <> o.home_score or g.away_score <> o.away_score)
