-- Static greenness mart per H3 cell.
-- Aggregates ESA pixels to H3 cell level (multiple pixels can map to same cell).
-- green_fraction: raw share of green area (trees + grass + shrubland) / total
-- green_index: ecology-weighted index (trees 1.0, grassland 0.6, shrubland 0.4)

select
    city,
    h3_cell,
    avg(lat)                                                            as lat,
    avg(lon)                                                            as lon,
    round(
        sum(green_m2) / nullif(sum(total_m2), 0)
    , 4)                                                                as green_fraction,
    round(
        (sum(trees_m2) * 1.0 + sum(grassland_m2) * 0.6 + sum(shrubland_m2) * 0.4)
        / nullif(sum(total_m2), 0)
    , 4)                                                                as green_index,
    sum(trees_m2)                                                       as trees_m2,
    sum(grassland_m2)                                                   as grassland_m2,
    sum(built_m2)                                                       as built_m2,
    sum(water_m2)                                                       as water_m2

from {{ source('raw', 'all_capitals_h3') }}

group by city, h3_cell