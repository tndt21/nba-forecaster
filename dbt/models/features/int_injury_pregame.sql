-- The last injury report published before tipoff, player by player. If a team had not sent its
-- list in that version, use the last list it did send.
with versions as (
    select
        game_key, team_key, reported_at,
        bool_or(is_not_submitted) as is_not_submitted
    from {{ ref('fct_injury_report') }}
    where is_before_tipoff
    group by all
),

last_version as (
    select game_key, max(reported_at) as reported_at
    from versions
    group by 1
),

chosen as (
    select
        s.game_key,
        s.team_key,
        l.reported_at as last_report_at,
        case
            when v.is_not_submitted then (
                select max(e.reported_at)
                from versions as e
                where e.game_key = s.game_key and e.team_key = s.team_key and not e.is_not_submitted
            )
            else l.reported_at
        end as used_report_at,
        coalesce(v.is_not_submitted, false) as was_not_submitted
    from {{ ref('fct_team_game') }} as s
    inner join last_version as l using (game_key)
    left join versions as v
        on v.game_key = s.game_key and v.team_key = s.team_key and v.reported_at = l.reported_at
)

select
    c.game_key,
    c.team_key,
    c.last_report_at,
    c.used_report_at,
    -- No list at all from this team yet. Its missing players are unknown, not zero.
    c.was_not_submitted and c.used_report_at is null as is_waiting_for_list,
    r.game_date,
    r.player_name,
    r.player_key,
    r.status,
    r.reason,
    w.miss_chance
from chosen as c
left join {{ ref('fct_injury_report') }} as r
    on r.game_key = c.game_key and r.team_key = c.team_key and r.reported_at = c.used_report_at
    and not r.is_not_submitted
left join {{ ref('injury_status_weights') }} as w using (status)
