-- How much each team is missing. "New" absences weigh a player by how many of the team's last 10
-- games they played, because Elo and recent form already reflect someone who has been out for weeks.
with team_games as (
    select
        game_key, team_key, game_date,
        row_number() over (partition by team_key order by game_date) as game_number
    from {{ ref('fct_team_game') }}
    where status = 'final'
),

upcoming as (
    select s.game_key, s.team_key, s.game_date, coalesce(max(t.game_number), 0) as games_before
    from {{ ref('fct_team_game') }} as s
    left join team_games as t on t.team_key = s.team_key and t.game_date < s.game_date
    group by all
),

appearances as (
    select p.player_key, t.team_key, t.game_number
    from {{ ref('fct_player_game') }} as p
    inner join team_games as t using (game_key, team_key)
    where p.played
),

listed as (
    select i.game_key, i.team_key, i.player_key, i.miss_chance, u.game_date, u.games_before
    from {{ ref('int_injury_pregame') }} as i
    inner join upcoming as u using (game_key, team_key)
    where i.player_key is not null and i.miss_chance > 0
),

recent as (
    select l.game_key, l.team_key, l.player_key, count(a.game_number) / 10.0 as share_of_last_10
    from listed as l
    left join appearances as a
        on a.player_key = l.player_key and a.team_key = l.team_key
        and a.game_number between l.games_before - 9 and l.games_before
    group by all
),

valued as (
    select l.*, f.game_score_20, f.minutes_20, r.share_of_last_10
    from listed as l
    asof left join {{ ref('int_player_form') }} as f
        on f.player_key = l.player_key and f.game_date < l.game_date
    inner join recent as r
        on r.game_key = l.game_key and r.team_key = l.team_key and r.player_key = l.player_key
),

amounts as (
    select
        game_key,
        team_key,
        miss_chance * game_score_20 as missing,
        miss_chance * game_score_20 * share_of_last_10 as newly_missing,
        miss_chance * minutes_20 * share_of_last_10 as minutes
    from valued
)

-- Added smallest first. Otherwise the order changes on every run, which changes the last digits and
-- with them the trained model's fingerprint.
select
    c.game_key,
    c.team_key,
    c.last_report_at,
    coalesce(sum(v.missing order by v.missing), 0) as missing_game_score,
    coalesce(sum(v.newly_missing order by v.newly_missing), 0) as newly_missing_game_score,
    coalesce(sum(v.minutes order by v.minutes), 0) as newly_missing_minutes
from (select distinct game_key, team_key, last_report_at from {{ ref('int_injury_pregame') }}) as c
left join amounts as v using (game_key, team_key)
group by all
