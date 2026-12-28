-- One row per game and venue. Two very different kinds of price sit here:
--   consensus: the median of many bookmakers with their margin removed. A fair forecast to compare
--              against, but NOT a price anyone could bet at, so bid and ask are empty.
--   kalshi:    a real bid and ask. Buying the home team costs the ask. Buying the away team costs
--              1 - bid. Fees are extra.
select
    g.game_key,
    'consensus' as venue,
    o.close_home_win_prob as home_win_prob,
    o.open_home_win_prob,
    cast(null as double) as bid,
    cast(null as double) as ask,
    false as is_tradable_price,
    true as is_closing,
    cast(null as timestamptz) as quoted_at,
    o.bookmakers,
    o.close_spread_home,
    o.close_total
from {{ ref('stg_odds') }} as o
inner join {{ ref('dim_team') }} as h on h.odds_team_name = o.home_team
inner join {{ ref('dim_team') }} as a on a.odds_team_name = o.away_team
inner join {{ ref('fct_game') }} as g
    on g.game_date = o.game_date and g.home_team_key = h.team_key and g.away_team_key = a.team_key
where o.close_home_win_prob is not null

union all

select
    g.game_key,
    'kalshi',
    (k.bid + k.ask) / 2,
    null,
    k.bid,
    k.ask,
    true,
    k.is_final_quote,
    k.quoted_at,
    null,
    null,
    null
from {{ ref('stg_kalshi') }} as k
inner join {{ ref('dim_team') }} as h on h.abbreviation = k.home_abbr
inner join {{ ref('dim_team') }} as a on a.abbreviation = k.away_abbr
inner join {{ ref('fct_game') }} as g
    on g.game_date = k.game_date and g.home_team_key = h.team_key and g.away_team_key = a.team_key
