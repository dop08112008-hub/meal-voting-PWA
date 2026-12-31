with from_events as (
    select
        household_id,
        menu_id,
        cast(null as varchar(200)) as menu_title,
        3 as priority
    from {{ ref('stg_mobile_events') }}
    where menu_id is not null
),
from_votes as (
    select
        household_id,
        menu_id,
        menu_title,
        2 as priority
    from {{ source('raw', 'app_menu_votes') }}
    where household_id in ('family_main', 'sim_benchmark')
      and menu_id is not null
),
from_sessions as (
    select
        household_id,
        final_menu_id as menu_id,
        final_menu_title as menu_title,
        1 as priority
    from {{ source('raw', 'app_meal_sessions') }}
    where household_id in ('family_main', 'sim_benchmark')
      and final_menu_id is not null
),
combined as (
    select * from from_sessions
    union all
    select * from from_votes
    union all
    select * from from_events
),
ranked as (
    select
        *,
        row_number() over (partition by household_id, menu_id order by priority asc, menu_title asc nulls last) as rn
    from combined
)
select
    md5(household_id || ':' || menu_id) as menu_combo_key,
    household_id,
    menu_id,
    coalesce(menu_title, menu_id) as menu_title
from ranked
where rn = 1
