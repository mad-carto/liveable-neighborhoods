{{
    config(
        materialized='incremental',
        unique_key=['city', 'h3_cell', 'time_utc'],
        on_schema_change='sync_all_columns'
    )
}}

with aq as (
    select * from {{ ref('mart_h3_air_quality_hourly') }}

    {% if is_incremental() %}
    where date_utc > (select max(date_utc) from {{ this }})
    {% endif %}
),

weather as (
    select * from {{ ref('mart_h3_weather_hourly') }}
),

greenness as (
    select * from {{ ref('mart_h3_greenness') }}
)

select
    aq.city,
    aq.h3_cell,
    aq.time_utc,
    aq.date_utc,
    aq.pm25,
    aq.no2,
    aq.o3,
    aq.aq_source,
    w.temperature_2m,
    w.apparent_temperature,
    w.relative_humidity_2m,
    g.green_fraction,
    g.trees_m2,
    g.built_m2,
    g.water_m2,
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