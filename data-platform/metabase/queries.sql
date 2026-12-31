-- =============================================================================
-- Metabase BI Queries — Hôm Nay Ăn Gì? (Gold Star Schema)
-- Every query strictly filters/partitions by household_id ('family_main' vs 'sim_benchmark').
-- =============================================================================

-- 1. Eating Habits & Late-Arrival Frequency
SELECT
    household_id,
    member_id,
    COUNT(*) AS total_checkins,
    COUNT(*) FILTER (WHERE status = 'eating') AS eating_count,
    COUNT(*) FILTER (WHERE status = 'late') AS late_count,
    COUNT(*) FILTER (WHERE status = 'not_eating') AS not_eating_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE status = 'late') / NULLIF(COUNT(*), 0),
        1
    ) AS late_rate_pct
FROM gold.fact_meal_checkin
WHERE household_id IN ('family_main', 'sim_benchmark')
GROUP BY household_id, member_id
ORDER BY household_id, late_rate_pct DESC;

-- 2. Weather & Vietnamese Lunar Vegetarian-Day Engagement
SELECT
    e.household_id,
    w.weather_bucket,
    w.display_label AS weather_label,
    d.is_vegetarian_day,
    COUNT(*) AS touch_events,
    COUNT(*) FILTER (WHERE e.event_type IN ('vote_cast', 'vote_change')) AS vote_events,
    COUNT(*) FILTER (WHERE e.event_type IN ('wheel_spin', 'wheel_accept')) AS wheel_events,
    ROUND(AVG(NULLIF(e.dwell_ms, 0)), 0) AS avg_dwell_ms
FROM gold.fact_touch_event e
LEFT JOIN gold.dim_weather w
    ON e.weather_bucket = w.weather_bucket
LEFT JOIN gold.dim_date_lunar d
    ON e.event_date = d.event_date
WHERE e.household_id IN ('family_main', 'sim_benchmark')
GROUP BY e.household_id, w.weather_bucket, w.display_label, d.is_vegetarian_day
ORDER BY e.household_id, w.weather_bucket, d.is_vegetarian_day;

-- 3. RecSys Acceptance Rate vs. Cook Override Rate
SELECT
    household_id,
    meal_slot,
    COUNT(*) AS finalized_meals,
    COUNT(*) FILTER (WHERE confirmation_mode = 'accepted_suggestion') AS accepted_count,
    COUNT(*) FILTER (WHERE is_cook_override) AS override_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE confirmation_mode = 'accepted_suggestion') / NULLIF(COUNT(*), 0),
        1
    ) AS acceptance_rate_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE is_cook_override) / NULLIF(COUNT(*), 0),
        1
    ) AS cook_override_rate_pct
FROM gold.fact_meal_outcome
WHERE household_id IN ('family_main', 'sim_benchmark')
GROUP BY household_id, meal_slot
ORDER BY household_id, meal_slot;

-- 4. Champion vs. Challenger Online/Offline Serving KPIs
SELECT
    household_id,
    model_variant,
    COUNT(*) AS meal_sessions_served,
    SUM(impressions) AS total_impressions,
    SUM(menu_taps) AS total_menu_taps,
    SUM(votes_cast) AS total_votes,
    SUM(wheel_spins) AS total_wheel_spins,
    ROUND(
        100.0 * SUM(votes_cast) / NULLIF(SUM(impressions), 0),
        2
    ) AS vote_ctr_pct,
    ROUND(
        1.0 * SUM(total_dwell_ms) / NULLIF(SUM(impressions), 0),
        0
    ) AS avg_dwell_ms_per_impression
FROM gold.fact_rec_serving_log
WHERE household_id IN ('family_main', 'sim_benchmark')
GROUP BY household_id, model_variant
ORDER BY household_id, model_variant;
