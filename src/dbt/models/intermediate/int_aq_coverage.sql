-- Classify each H3 cell in the ESA grid by air quality data availability.
--
-- DIRECT:   at least one OpenAQ sensor sits inside this cell
-- NEIGHBOR: no sensor in cell, but sensor(s) in the 6 surrounding cells
-- NONE:     no sensor within 1 ring → will use Open-Meteo fallback

with esa_cells as (
    select distinct
        city,
        h3_cell
    from {{ ref('stg_esa__h3_landcover') }}
),

sensors as (
    select distinct
        city,
        h3_cell,
        sensor_id,
        parameter
    from {{ ref('int_sensors_to_h3') }}
),

-- cells that have a sensor directly inside them
direct as (
    select
        e.city,
        e.h3_cell,
        'DIRECT' as coverage_type
    from esa_cells e
    inner join sensors s
        on e.city    = s.city
        and e.h3_cell = s.h3_cell
),

-- cells with no direct sensor — check neighbors
no_direct as (
    select
        e.city,
        e.h3_cell
    from esa_cells e
    left join direct d
        on e.city    = d.city
        and e.h3_cell = d.h3_cell
    where d.h3_cell is null
),

-- for each cell without a direct sensor, check if any neighbor has one
neighbor as (
    select distinct
        nd.city,
        nd.h3_cell,
        'NEIGHBOR' as coverage_type
    from no_direct nd
    -- h3_grid_disk returns the cell + its 6 neighbors (ring 1)
    -- we unnest and check if any neighbor has a sensor
    inner join sensors s
        on nd.city = s.city
        and s.h3_cell in (
            select unnest(h3_grid_disk(nd.h3_cell, 1))
        )
),

-- cells with neither direct nor neighbor coverage
none_coverage as (
    select
        nd.city,
        nd.h3_cell,
        'NONE' as coverage_type
    from no_direct nd
    left join neighbor n
        on nd.city    = n.city
        and nd.h3_cell = n.h3_cell
    where n.h3_cell is null
)

select * from direct
union all
select * from neighbor
union all
select * from none_coverage