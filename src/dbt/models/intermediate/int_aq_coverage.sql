with esa_cells as (
    select distinct
        city,
        h3_latlng_to_cell_string(lat, lon, {{ var('h3_resolution') }}) as h3_cell
    from {{ source('raw', 'all_capitals_h3') }}
),

sensors as (
    select distinct
        city,
        h3_cell,
        sensor_id,
        parameter
    from {{ ref('int_sensors_to_h3') }}
),

direct as (
    select
        e.city,
        e.h3_cell,
        'DIRECT' as coverage_type
    from esa_cells e
    inner join sensors s
        on  e.city    = s.city
        and e.h3_cell = s.h3_cell
),

no_direct as (
    select
        e.city,
        e.h3_cell
    from esa_cells e
    left join direct d
        on  e.city    = d.city
        and e.h3_cell = d.h3_cell
    where d.h3_cell is null
),

neighbor as (
    select distinct
        nd.city,
        nd.h3_cell,
        'NEIGHBOR' as coverage_type
    from no_direct nd
    inner join sensors s
        on  nd.city = s.city
        and s.h3_cell in (
            select unnest(h3_grid_disk(nd.h3_cell, 1))
        )
),

none_coverage as (
    select
        nd.city,
        nd.h3_cell,
        'NONE' as coverage_type
    from no_direct nd
    left join neighbor n
        on  nd.city    = n.city
        and nd.h3_cell = n.h3_cell
    where n.h3_cell is null
)

select * from direct
union all
select * from neighbor
union all
select * from none_coverage