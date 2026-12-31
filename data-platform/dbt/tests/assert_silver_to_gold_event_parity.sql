-- Fails if silver.mobile_events (allowed households) and gold.fact_touch_event counts diverge.
with silver_cnt as (
    select
        count(*) as total_rows,
        count(distinct event_id) as distinct_events
    from {{ source('silver', 'mobile_events') }}
    where household_id in ('family_main', 'sim_benchmark')
),
gold_cnt as (
    select
        count(*) as total_rows,
        count(distinct event_id) as distinct_events
    from {{ ref('fact_touch_event') }}
)
select
    silver_cnt.total_rows as silver_rows,
    gold_cnt.total_rows as gold_rows,
    silver_cnt.distinct_events as silver_distinct,
    gold_cnt.distinct_events as gold_distinct
from silver_cnt
cross join gold_cnt
where silver_cnt.total_rows != gold_cnt.total_rows
   or silver_cnt.distinct_events != gold_cnt.distinct_events
