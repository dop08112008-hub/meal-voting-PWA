with from_app as (
    select
        household_id,
        member_id,
        name as member_name,
        role_label,
        is_default_cook,
        1 as priority
    from {{ source('raw', 'app_members') }}
    where household_id in ('family_main', 'sim_benchmark')
),
from_events as (
    select distinct
        household_id,
        member_id,
        member_id as member_name,
        cast(null as varchar(40)) as role_label,
        false as is_default_cook,
        2 as priority
    from {{ ref('stg_mobile_events') }}
    where member_id is not null
),
combined as (
    select * from from_app
    union all
    select * from from_events
),
ranked as (
    select
        *,
        row_number() over (partition by household_id, member_id order by priority asc) as rn
    from combined
)
select
    md5(household_id || ':' || member_id) as member_key,
    household_id,
    member_id,
    member_name,
    role_label,
    is_default_cook
from ranked
where rn = 1
