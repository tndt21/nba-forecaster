select 'fct_player_game' as in_table, game_key || player_key as row_key
from {{ ref('fct_player_game') }}
group by all
having count(*) > 1
union all
select 'fct_odds', game_key || venue
from {{ ref('fct_odds') }}
group by all
having count(*) > 1
union all
select 'bridge_injury_player', concat_ws('|', season, nba_team_id, nba_player_id, player_name)
from {{ ref('bridge_injury_player') }}
group by all
having count(*) > 1
