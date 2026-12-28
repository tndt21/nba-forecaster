with daily as (
    select
        season, report_datetime, game_date, home_team_abbr, away_team_abbr,
        game_id as nba_game_id, team_id as nba_team_id, person_id as nba_player_id,
        report_player_name, current_status, reason
    from {{ source('raw', 'injury_report') }}
),

-- Today's newest report from the NBA's website, until the daily dataset catches up with it.
live as (
    select
        cast(season as bigint), cast(report_datetime as timestamp) as report_datetime,
        cast(game_date as date), home_team_abbr, away_team_abbr,
        cast(null as varchar), cast(team_id as bigint), cast(null as bigint),
        report_player_name, current_status, reason
    from {{ source('raw', 'injury_live') }}
    where cast(report_datetime as timestamp) > (select max(report_datetime) from daily)
),

reports as (
    select * from daily
    union all
    select * from live
)

select
    season,
    report_datetime at time zone 'America/New_York' as reported_at,
    game_date,
    home_team_abbr,
    away_team_abbr,
    nba_game_id,
    nba_team_id,
    nba_player_id,
    report_player_name as player_name,
    {{ name_key('report_player_name') }} as name_key,
    current_status as status,
    reason,
    coalesce(reason = 'NOT YET SUBMITTED', false) as is_not_submitted
from reports
