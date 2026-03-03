-- Clean Open-Meteo hourly air quality.
-- One row per (city, h3_cell, hour).

with source as (
    select * from {{ source('raw', 'openmeteo_air_quality') }}
)

select
    city,
    h3_cell,
    time_utc,
    time_utc::date                      as date_utc,
    round(pm2_5::double, 2)             as pm2_5,
    round(nitrogen_dioxide::double, 2)  as nitrogen_dioxide,
    round(ozone::double, 2)             as ozone

from source

where time_utc is not null