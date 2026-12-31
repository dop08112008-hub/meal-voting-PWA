with from_app as (
    select
        md5('app:' || household_id || ':' || meal_session_id || ':' || member_id) as vote_key,
        household_id,
        meal_session_id,
        member_id,
        menu_id,
        'app_state'::varchar(48) as event_type,
        (updated_at at time zone 'Asia/Ho_Chi_Minh')::date as event_date,
        updated_at as voted_at_vn
    from {{ source('raw', 'app_menu_votes') }}
    where household_id in ('family_main', 'sim_benchmark')
),
from_events as (
    select
        md5('ev:' || event_id) as vote_key,
        household_id,
        meal_session_id,
        member_id,
        menu_id,
        event_type,
        event_date,
        event_ts_vn as voted_at_vn
    from {{ ref('stg_mobile_events') }}
    where event_type in ('vote_cast', 'vote_change')
)
select * from from_app
union all
select * from from_events
