select
    event_id,
    case
        when member_id is not null then md5(household_id || ':' || member_id)
        else null
    end as member_key,
    household_id,
    member_id,
    session_id,
    meal_session_id,
    event_type,
    device_os,
    model_variant,
    event_ts_vn,
    event_date,
    event_hour,
    meal_slot_inferred,
    dwell_ms,
    session_dwell_ms,
    scroll_depth_pct,
    menu_id,
    weather_bucket,
    is_vegetarian_day
from {{ ref('stg_mobile_events') }}
