{{
    config(
        materialized='incremental',
        unique_key=['city', 'h3_cell', 'time_utc'],
        on_schema_change='sync_all_columns'
    )
}}

with coverage as (
    select * from {{ ref('int_aq_coverage') }}
),

openaq_hourly as (
    select
        m.city,
        s.h3_cell,
        m.time_utc,
        m.parameter,
        m.value
    from {{ ref('stg_openaq__measurements') }} m
    inner join {{ ref('int_sensors_to_h3') }} s
        on m.sensor_id = s.sensor_id

    {% if is_incremental() %}
    where m.time_utc::date > (select max(date_utc) from {{ this }})
    {% endif %}
),

direct_aq as (
    select
        c.city,
        c.h3_cell,
        o.time_utc,
        round(avg(case when o.parameter = 'pm25' then o.value end), 2) as pm25,
        round(avg(case when o.parameter = 'no2'  then o.value end), 2) as no2,
        round(avg(case when o.parameter = 'o3'   then o.value end), 2) as o3,
        'openaq_direct' as aq_source
    from coverage c
    inner join openaq_hourly o
        on  c.city     = o.city
        and c.h3_cell  = o.h3_cell
    where c.coverage_type = 'DIRECT'
    group by c.city, c.h3_cell, o.time_utc
),

neighbor_aq as (
    select
        c.city,
        c.h3_cell,
        o.time_utc,
        round(avg(case when o.parameter = 'pm25' then o.value end), 2) as pm25,
        round(avg(case when o.parameter = 'no2'  then o.value end), 2) as no2,
        round(avg(case when o.parameter = 'o3'   then o.value end), 2) as o3,
        'openaq_neighbor' as aq_source
    from coverage c
    inner join openaq_hourly o
        on  c.city    = o.city
        and o.h3_cell in (
            select unnest(h3_grid_disk(c.h3_cell, 1))
        )
    where c.coverage_type = 'NEIGHBOR'
    group by c.city, c.h3_cell, o.time_utc
),

openmeteo_aq as (
    select
        c.city,
        c.h3_cell,
        a.time_utc,
        a.pm2_5            as pm25,
        a.nitrogen_dioxide as no2,
        a.ozone            as o3,
        'openmeteo'        as aq_source
    from coverage c
    inner join {{ ref('stg_openmeteo__air_quality') }} a
        on  c.city     = a.city
        and c.h3_cell  = a.h3_cell
    where c.coverage_type = 'NONE'

    {% if is_incremental() %}
    and a.time_utc::date > (select max(date_utc) from {{ this }})
    {% endif %}
),

combined as (
    select * from direct_aq
    union all
    select * from neighbor_aq
    union all
    select * from openmeteo_aq
)

select
    city,
    h3_cell,
    time_utc,
    time_utc::date as date_utc,
    pm25,
    no2,
    o3,
    aq_source
from combined