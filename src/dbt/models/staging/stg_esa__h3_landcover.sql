-- Clean ESA WorldCover wide format.
-- One row per H3 cell with area per land cover class + greenness metrics.

with source as (
    select * from {{ source('raw', 'all_capitals_h3') }}
),

recomputed as (
    select
        city,
        h3_latlng_to_cell_string(lat, lon, 7) as h3_cell,
        lat,
        lon,
        coalesce(trees_m2,       0) as trees_m2,
        coalesce(shrubland_m2,   0) as shrubland_m2,
        coalesce(grassland_m2,   0) as grassland_m2,
        coalesce(cropland_m2,    0) as cropland_m2,
        coalesce(built_m2,       0) as built_m2,
        coalesce(bare_m2,        0) as bare_m2,
        coalesce(water_m2,       0) as water_m2,
        coalesce(wetland_m2,     0) as wetland_m2,
        coalesce(nodata_m2,      0) as nodata_m2,
        coalesce(lichen_m2,      0) as lichen_m2,
        coalesce(snow_m2,        0) as snow_m2,
        coalesce(green_m2,       0) as green_m2,
        coalesce(total_m2,       0) as total_m2,
        coalesce(green_fraction, 0) as green_fraction
    from source
),

deduplicated as (
    select *
    from recomputed
    qualify row_number() over (
        partition by h3_cell
        order by total_m2 desc
    ) = 1
)

select * from deduplicated