-- Static greenness mart per H3 cell.
-- Uses pre-computed ESA WorldCover area summaries loaded in raw.all_capitals_h3.

select
    city,
    h3_cell,
    round(avg(green_fraction), 4)           as green_fraction,
    round(avg(green_m2), 2)                 as green_m2,
    round(avg(total_m2), 2)                 as total_m2,
    round(avg(trees_m2), 2)                 as trees_m2,
    round(avg(shrubland_m2), 2)             as shrubland_m2,
    round(avg(grassland_m2), 2)             as grassland_m2,
    round(avg(cropland_m2), 2)              as cropland_m2,
    round(avg(built_m2), 2)                 as built_m2,
    round(avg(bare_m2), 2)                  as bare_m2,
    round(avg(water_m2), 2)                 as water_m2,
    round(avg(wetland_m2), 2)               as wetland_m2,
    round(avg(lat), 6)                      as lat,
    round(avg(lon), 6)                      as lon
from {{ source('raw', 'all_capitals_h3') }}
where h3_cell is not null

group by city, h3_cell
