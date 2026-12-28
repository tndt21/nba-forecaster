-- NBA game ids starting 001 are preseason, which this project leaves out.
select distinct i.nba_game_id
from {{ ref('stg_injury_report') }} as i
inner join {{ ref('dim_team') }} as h on h.abbreviation = i.home_team_abbr
left join {{ ref('fct_game') }} as g on g.game_date = i.game_date and g.home_team_key = h.team_key
where g.game_key is null and i.nba_game_id not like '001%'
