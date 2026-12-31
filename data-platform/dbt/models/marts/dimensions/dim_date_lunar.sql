with dates_from_events as (
    select
        event_date as date_day,
        bool_or(is_vegetarian_day) as is_vegetarian_day,
        max(lunar_day) as lunar_day,
        max(lunar_month) as lunar_month,
        max(holiday_name) as holiday_name
    from {{ ref('stg_mobile_events') }}
    group by event_date
),
dates_from_sessions as (
    select
        meal_date as date_day,
        false as is_vegetarian_day,
        cast(null as smallint) as lunar_day,
        cast(null as smallint) as lunar_month,
        cast(null as varchar(120)) as holiday_name
    from {{ source('raw', 'app_meal_sessions') }}
    where household_id in ('family_main', 'sim_benchmark')
),
all_dates as (
    select * from dates_from_events
    union all
    select * from dates_from_sessions
),
collapsed as (
    select
        date_day,
        bool_or(is_vegetarian_day) as is_vegetarian_day,
        max(lunar_day) as lunar_day,
        max(lunar_month) as lunar_month,
        max(holiday_name) as holiday_name
    from all_dates
    group by date_day
)
select
    date_day as event_date,
    extract(isodow from date_day)::smallint as day_of_week,
    (extract(isodow from date_day) >= 6) as is_weekend,
    is_vegetarian_day,
    lunar_day,
    lunar_month,
    holiday_name
from collapsed
