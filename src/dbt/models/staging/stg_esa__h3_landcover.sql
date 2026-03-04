-- Clean ESA WorldCover wide format.
-- One row per H3 cell with area per land cover class + greenness metrics.

with source as (
    select * from {{ source('raw', 'all_capitals_h3') }}
)

select
    city,

    -- recompute h3_cell from lat/lon directly (original h3_cell has swapped coords)
    h3_latlng_to_cell_string(lat, lon, 7) as h3_cell,

    lat,
    lon,

    -- land cover areas (m²) — coalesce nulls to 0
    coalesce(trees_m2,      0) as trees_m2,
    coalesce(shrubland_m2,  0) as shrubland_m2,
    coalesce(grassland_m2,  0) as grassland_m2,
    coalesce(cropland_m2,   0) as cropland_m2,
    coalesce(built_m2,      0) as built_m2,
    coalesce(bare_m2,       0) as bare_m2,
    coalesce(water_m2,      0) as water_m2,
    coalesce(wetland_m2,    0) as wetland_m2,
    coalesce(nodata_m2,     0) as nodata_m2,
    coalesce(lichen_m2,     0) as lichen_m2,
    coalesce(snow_m2,       0) as snow_m2,

    -- pre-computed greenness metrics
    coalesce(green_m2,      0) as green_m2,
    coalesce(total_m2,      0) as total_m2,
    coalesce(green_fraction, 0) as green_fraction

from source