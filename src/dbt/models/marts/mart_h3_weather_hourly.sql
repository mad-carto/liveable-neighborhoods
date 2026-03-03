{{
    config(
        materialized='incremental',
        unique_key=['city', 'h3_cell', 'time_utc'],
        on_schema_change='sync_all_columns'
    )
}}

select
    city,
    h3_cell,
    time_utc,
    time_utc::date       as date_utc,
    temperature_2m,
    apparent_temperature,
    relative_humidity_2m

from {{ ref('stg_openmeteo__weather') }}

{% if is_incremental() %}
where time_utc::date > (select max(date_utc) from {{ this }})
{% endif %}