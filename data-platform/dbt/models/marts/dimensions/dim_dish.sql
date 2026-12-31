select
    md5(household_id || ':' || dish_id) as dish_key,
    household_id,
    dish_id,
    name as dish_name,
    category,
    prep_minutes,
    is_vegetarian,
    spicy_level,
    is_custom
from {{ source('raw', 'app_dishes') }}
where household_id in ('family_main', 'sim_benchmark')
