-- Share of listed player-days matched to an ESPN player. It has been above 99% overall.
select matched
from (
    select sum(game_days) filter (where player_key is not null) / sum(game_days) as matched
    from {{ ref('bridge_injury_player') }}
)
where matched < 0.97
