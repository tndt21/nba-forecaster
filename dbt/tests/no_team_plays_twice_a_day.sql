-- Form is joined by date, which is only safe while this holds.
select team_key, game_date
from {{ ref('fct_team_game') }}
group by all
having count(*) > 1
