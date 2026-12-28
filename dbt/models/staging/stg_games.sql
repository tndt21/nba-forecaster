with games as (
    select
        'nba' as league,
        {{ league_key('game_id') }} as game_key,
        game_id as espn_game_id,
        season,
        case
            when type_abbreviation = 'CC' then 'cup_final'
            when season_type = 2 then 'regular'
            when season_type = 3 then 'playoffs'
            when season_type = 5 then 'play_in'
        end as game_type,
        coalesce(cast(c.tipoff_et as date), s.game_date) as game_date,
        coalesce(c.tipoff_et at time zone 'America/New_York', s.game_date_time) as tipoff_at,
        {{ league_key('home_id') }} as home_team_key,
        {{ league_key('away_id') }} as away_team_key,
        coalesce(neutral_site, false)
            or coalesce(venue_full_name = '{{ var("bubble_venue") }}', false) as is_neutral_site,
        venue_full_name as venue,
        case
            when status_type_name in ('STATUS_POSTPONED', 'STATUS_CANCELED') then 'called_off'
            when status_type_completed then 'final'
            else 'scheduled'
        end as status,
        home_score,
        away_score
    from {{ source('raw', 'schedule') }} as s
    left join {{ ref('tipoff_corrections') }} as c on c.espn_game_id = s.game_id
)

-- A game that has not finished has no score, even if ESPN sends 0-0 or a live one.
select
    * exclude (home_score, away_score),
    case when status = 'final' then home_score end as home_score,
    case when status = 'final' then away_score end as away_score
from games
