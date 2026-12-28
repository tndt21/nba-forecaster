-- One row per game, played or to come, holding only what was known before tipoff.
-- `home_won` is the answer to predict. It is the only column that comes from the game itself.
with sides as (
    select
        s.game_key, s.team_key, s.is_home, s.season, s.game_date,
        f.game_date as form_as_of,
        -- Season records start again every year. Rolling form carries over the summer.
        case when f.season = s.season then f.season_games else 0 end as season_games,
        case when f.season = s.season then f.season_win_pct end as season_win_pct,
        f.net_rating_10, f.net_rating_30, f.pace_30,
        f.shooting_edge_30, f.turnover_edge_30, f.rebound_edge_30, f.free_throw_edge_30,
        least(c.days_since_last_game, 7) as rest_days,
        c.games_last_6_days,
        i.last_report_at,
        i.missing_game_score, i.newly_missing_game_score, i.newly_missing_minutes
    from {{ ref('fct_team_game') }} as s
    asof left join {{ ref('int_team_form') }} as f
        on f.team_key = s.team_key and f.game_date < s.game_date
    left join {{ ref('int_team_schedule') }} as c
        on c.game_key = s.game_key and c.team_key = s.team_key
    left join {{ ref('int_team_injuries') }} as i
        on i.game_key = s.game_key and i.team_key = s.team_key
),

{% set per_team = [
    'season_games', 'season_win_pct', 'net_rating_10', 'net_rating_30', 'pace_30',
    'shooting_edge_30', 'turnover_edge_30', 'rebound_edge_30', 'free_throw_edge_30',
    'rest_days', 'games_last_6_days',
    'missing_game_score', 'newly_missing_game_score', 'newly_missing_minutes'
] %}

league_days as (
    select
        league, game_date,
        sum(cast(home_won as integer)) as home_wins,
        count(*) as games
    from {{ ref('fct_game') }}
    where status = 'final' and not is_neutral_site
    group by all
),

-- Home advantage has shrunk over the years, so track how often home teams won over the past year.
league_form as (
    select
        g.league, g.game_date,
        sum(d.home_wins) / nullif(sum(d.games), 0) as league_home_win_pct
    from (select distinct league, game_date from {{ ref('fct_game') }}) as g
    left join league_days as d
        on d.league = g.league
        and d.game_date < g.game_date and d.game_date >= g.game_date - interval 365 days
    group by all
)

select
    g.game_key,
    g.league,
    g.season,
    g.game_type,
    g.game_date,
    g.tipoff_at,
    g.status,
    g.home_team_key,
    g.away_team_key,
    g.is_neutral_site,
    g.game_type in ('playoffs', 'play_in') as is_postseason,
    e.home_elo,
    e.away_elo,
    e.elo_home_win_prob,
    r.home_roster_rating,
    r.away_roster_rating,
    l.league_home_win_pct,
    h.form_as_of as home_form_as_of,
    a.form_as_of as away_form_as_of,
    coalesce(h.last_report_at, a.last_report_at) as injury_report_at,
    h.last_report_at is not null as has_injury_report,
    {% for column in per_team %}
    h.{{ column }} as home_{{ column }},
    a.{{ column }} as away_{{ column }},
    {% endfor %}
    g.home_won
from {{ ref('fct_game') }} as g
inner join {{ ref('int_elo') }} as e using (game_key)
inner join {{ ref('int_roster') }} as r using (game_key)
inner join sides as h on h.game_key = g.game_key and h.is_home
inner join sides as a on a.game_key = g.game_key and not a.is_home
left join league_form as l on l.league = g.league and l.game_date = g.game_date
