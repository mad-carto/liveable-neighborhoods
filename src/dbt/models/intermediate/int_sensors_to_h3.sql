-- Snap each OpenAQ sensor to its H3 cell using h3_latlng_to_cell.
-- One row per sensor with its H3 cell assignment.

with sensors as (
    select
        sensor_id,
        location_id,
        city,
        parameter,
        lat,
        lon,
        locality
    from {{ source('raw', 'openaq_sensors') }}
    where lat is not null
      and lon is not null
)

select
    sensor_id,
    location_id,
    city,
    parameter,
    lat,
    lon,
    locality,
    h3_latlng_to_cell(lat, lon, {{ var('h3_resolution') }}) as h3_cell

from sensors