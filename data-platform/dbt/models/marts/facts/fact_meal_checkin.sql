with from_app as (
    select
        household_id,
        meal_session_id,
        member_id,
        status,
        eta_time,
        updated_at as checkin_ts,
        1 as priority
    from {{ source('raw', 'app_meal_checkins') }}
    where household_id in ('family_main', 'sim_benchmark')
),
from_events as (
    select
        household_id,
        meal_session_id,
        member_id,
        payload->>'status' as status,
        payload->>'eta_time' as eta_time,
        event_ts_vn as checkin_ts,
        2 as priority
    from {{ ref('stg_mobile_events') }}
    where event_type = 'checkin_submit'
      and meal_session_id is not null
      and member_id is not null
),
combined as (
    select * from from_app
    union all
    select * from from_events
),
ranked as (
    select
        *,
        row_number() over (
            partition by household_id, meal_session_id, member_id
            order by priority asc, checkin_ts desc nulls last
        ) as rn
    from combined
)
select
    md5(household_id || ':' || meal_session_id || ':' || member_id) as checkin_key,
    household_id,
    meal_session_id,
    member_id,
    status,
    eta_time,
    checkin_ts
from ranked
where rn = 1
