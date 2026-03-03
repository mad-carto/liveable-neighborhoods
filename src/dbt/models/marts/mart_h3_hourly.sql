-- Primary Streamlit mart.
-- One row per (city, h3_cell, hour) with all metrics joined:
-- air quality (3-tier), weather, and greenness.
--
-- Streamlit queries this table only:
--   SELECT * FROM marts.mart_h3_hourly
--   WHERE city = ? AND date_utc = ?

with aq as (
    select * from {{ ref('mart_h3_air_quality_hourly') }}
),

weather as (
    select * from {{ ref('mart_h3_weather_hourly') }}
),

greenness as (
    select * from {{ ref('mart_h3_greenness') }}
)

select
    -- dimensions
    aq.city,
    aq.h3_cell,
    aq.time_utc,
    aq.date_utc,

    -- air quality
    aq.pm25,
    aq.no2,
    aq.o3,
    aq.aq_source,

    -- weather
    w.temperature_2m,
    w.apparent_temperature,
    w.relative_humidity_2m,

    -- greenness (static, same value for all hours)
    g.green_fraction,
    g.trees_m2,
    g.built_m2,
    g.water_m2,

    -- coordinates for map rendering
    g.lat,
    g.lon

from aq
left join weather w
    on  aq.city     = w.city
    and aq.h3_cell  = w.h3_cell
    and aq.time_utc = w.time_utc
left join greenness g
    on  aq.city    = g.city
    and aq.h3_cell = g.h3_cell