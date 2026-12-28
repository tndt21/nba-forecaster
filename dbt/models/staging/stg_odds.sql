select
    game_id as odds_game_id,
    date_et as game_date,
    home_team,
    away_team,
    home_score,
    away_score,
    bookmakers,
    open_home_win_prob,
    close_home_win_prob,
    close_fair_home_odds,
    close_fair_away_odds,
    open_spread_home,
    close_spread_home,
    open_total,
    close_total
from {{ source('raw', 'odds') }}
