select
    md5(
        household_id || ':' || coalesce(meal_session_id, 'none') || ':' ||
        model_variant || ':' || event_date::text
    ) as serving_key,
    household_id,
    meal_session_id,
    model_variant,
    event_date,
    count(*) filter (where event_type = 'menu_impression') as impressions,
    count(*) filter (where event_type = 'menu_tap') as menu_taps,
    count(*) filter (where event_type in ('vote_cast', 'vote_change')) as votes_cast,
    count(*) filter (where event_type in ('wheel_spin', 'wheel_accept')) as wheel_spins,
    coalesce(sum(dwell_ms), 0) as total_dwell_ms,
    max(weather_bucket) as weather_bucket
from {{ ref('stg_mobile_events') }}
group by household_id, meal_session_id, model_variant, event_date
