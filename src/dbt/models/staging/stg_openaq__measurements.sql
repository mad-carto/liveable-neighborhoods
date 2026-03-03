-- Clean OpenAQ hourly measurements.
-- One row per (sensor, hour) with normalised parameter names.

with source as (
    select * from {{ source('raw', 'openaq_measurements') }}
),

cleaned as (
    select
        sensor_id,
        location_id,
        city,
        parameter,
        value,
        unit,
        lat,
        lon,
        locality,
        time_utc,
        time_utc::date as date_utc

    from source

    where
        -- remove nulls
        value      is not null
        and time_utc is not null
        -- remove physically impossible values
        and case
            when parameter = 'pm25' then value between 0 and 2000
            when parameter = 'no2'  then value between 0 and 2000
            when parameter = 'o3'   then value between 0 and 2000
            else true
        end
)

select * from cleaned