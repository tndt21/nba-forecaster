-- One row per real game, played or still to come. The join drops All-Star games, whose teams are
-- not franchises. A postponed game comes back under a new id, so the old row is dropped too.
select
    g.*,
    g.home_score > g.away_score as home_won,
    g.home_score - g.away_score as home_margin
from {{ ref('stg_games') }} as g
inner join {{ ref('dim_team') }} as h on h.team_key = g.home_team_key
inner join {{ ref('dim_team') }} as a on a.team_key = g.away_team_key
where g.status <> 'called_off'
