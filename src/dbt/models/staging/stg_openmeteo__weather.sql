-- Clean Open-Meteo hourly weather.
-- One row per (city, h3_cell, hour).

with source as (
    select * from {{ source('raw', 'openmeteo_weather') }}
)

select
    city,
    h3_cell,
    time_utc,
    time_utc::date                          as date_utc,
    round(temperature_2m::double, 2)        as temperature_2m,
    round(apparent_temperature::double, 2)  as apparent_temperature,
    round(relative_humidity_2m::double, 1)  as relative_humidity_2m

from source

where time_utc is not null