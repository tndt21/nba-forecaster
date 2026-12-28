select n.source_rows, n.joined_rows
from (
    select
        (select count(*) from {{ ref('stg_odds') }} where close_home_win_prob is not null) as source_rows,
        (select count(*) from {{ ref('fct_odds') }} where venue = 'consensus') as joined_rows
) as n
where n.source_rows <> n.joined_rows
