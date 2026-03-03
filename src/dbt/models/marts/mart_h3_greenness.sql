-- Static greenness index per H3 cell.
-- This is a static mart — only changes if ESA data is reloaded.

select
    city,
    h3_cell,
    lat,
    lon,
    round(green_fraction, 2) as green_fraction,
    green_m2,
    total_m2,
    trees_m2,
    shrubland_m2,
    grassland_m2,
    built_m2,
    water_m2

from {{ ref('stg_esa__h3_landcover') }}