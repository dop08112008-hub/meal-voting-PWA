select
    'hot'::varchar(24) as weather_bucket,
    'Trời nắng nóng'::varchar(64) as display_label,
    '>= 31.5°C'::varchar(32) as temp_hint
union all
select
    'rainy_cool'::varchar(24) as weather_bucket,
    'Trời mưa / mát lạnh'::varchar(64) as display_label,
    '<= 26°C or rain'::varchar(32) as temp_hint
union all
select
    'mild'::varchar(24) as weather_bucket,
    'Thời tiết dễ chịu'::varchar(64) as display_label,
    '26–31.5°C'::varchar(32) as temp_hint
