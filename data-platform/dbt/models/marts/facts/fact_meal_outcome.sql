with from_sessions as (
    select
        household_id,
        meal_session_id,
        meal_date,
        meal_slot,
        final_menu_id,
        confirmation_mode,
        (confirmation_mode = 'cook_override') as is_cook_override,
        confirmed_at as outcome_ts,
        1 as priority
    from {{ source('raw', 'app_meal_sessions') }}
    where household_id in ('family_main', 'sim_benchmark')
      and status = 'finalized'
),
from_events as (
    select
        household_id,
        meal_session_id,
        event_date as meal_date,
        meal_slot_inferred as meal_slot,
        coalesce(payload->>'final_menu_id', menu_id) as final_menu_id,
        case
            when event_type = 'cook_override_menu' then 'cook_override'
            when event_type = 'cook_announce_menu' then 'cook_announced'
            else 'accepted_suggestion'
        end as confirmation_mode,
        (event_type = 'cook_override_menu') as is_cook_override,
        event_ts_vn as outcome_ts,
        2 as priority
    from {{ ref('stg_mobile_events') }}
    where event_type in ('cook_confirm_suggestion', 'cook_override_menu', 'cook_announce_menu')
      and meal_session_id is not null
),
combined as (
    select * from from_sessions
    union all
    select * from from_events
),
ranked as (
    select
        *,
        row_number() over (
            partition by household_id, meal_session_id
            order by priority asc, outcome_ts desc nulls last
        ) as rn
    from combined
)
select
    md5(household_id || ':' || meal_session_id) as outcome_key,
    household_id,
    meal_session_id,
    meal_date,
    meal_slot,
    final_menu_id,
    confirmation_mode,
    is_cook_override,
    outcome_ts
from ranked
where rn = 1
