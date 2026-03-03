-- Hourly weather per H3 cell from Open-Meteo.
-- One row per (city, h3_cell, hour).

select
    city,
    h3_cell,
    time_utc,
    time_utc::date       as date_utc,
    temperature_2m,
    apparent_temperature,
    relative_humidity_2m

from {{ ref('stg_openmeteo__weather') }}