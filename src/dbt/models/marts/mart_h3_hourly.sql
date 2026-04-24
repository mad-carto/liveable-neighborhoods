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

greenness as (
    select * from {{ ref('mart_h3_greenness') }}
)

select
    aq.city,
    aq.h3_cell,
    aq.time_utc,
    aq.date_utc,
    aq.pm25,
    aq.pm10,
    aq.no2,
    aq.o3,
    aq.so2,
    aq.aq_source,
    g.green_fraction,
    g.green_m2,
    g.total_m2,
    g.trees_m2,
    g.shrubland_m2,
    g.grassland_m2,
    g.cropland_m2,
    g.built_m2,
    g.bare_m2,
    g.water_m2,
    g.wetland_m2,
    g.lat,
    g.lon

from aq
left join greenness g
    on  aq.city    = g.city
    and aq.h3_cell = g.h3_cell
