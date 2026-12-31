-- Fails if any invalid household_id leaks into Gold models or an event_id crosses households.
with invalid_households as (
    select 'fact_touch_event' as model_name, household_id from {{ ref('fact_touch_event') }}
    where household_id not in ('family_main', 'sim_benchmark')
    union all
    select 'dim_member' as model_name, household_id from {{ ref('dim_member') }}
    where household_id not in ('family_main', 'sim_benchmark')
    union all
    select 'fact_menu_vote' as model_name, household_id from {{ ref('fact_menu_vote') }}
    where household_id not in ('family_main', 'sim_benchmark')
    union all
    select 'fact_meal_outcome' as model_name, household_id from {{ ref('fact_meal_outcome') }}
    where household_id not in ('family_main', 'sim_benchmark')
    union all
    select 'fact_rec_serving_log' as model_name, household_id from {{ ref('fact_rec_serving_log') }}
    where household_id not in ('family_main', 'sim_benchmark')
),
cross_household_events as (
    select
        'fact_touch_event_dup' as model_name,
        event_id as household_id
    from {{ ref('fact_touch_event') }}
    group by event_id
    having count(distinct household_id) > 1
)
select * from invalid_households
union all
select * from cross_household_events
