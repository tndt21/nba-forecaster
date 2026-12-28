select
    ticker,
    cast(game_date as date) as game_date,
    home_abbr,
    away_abbr,
    cast(quoted_at as timestamptz) as quoted_at,
    cast(is_final_quote as boolean) as is_final_quote,
    cast(bid as double) as bid,
    cast(ask as double) as ask
from {{ source('raw', 'kalshi') }}
