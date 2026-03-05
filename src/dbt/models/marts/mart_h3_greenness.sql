-- Static greenness mart per H3 cell.
-- Aggregates ESA pixels to H3 cell level (multiple pixels can map to same cell).
-- Uses pre-computed green_fraction from source, averaged across pixels per cell.

select
    city,
    h3_cell,
    avg(lat)                                as lat,
    avg(lon)                                as lon,
    round(avg(green_fraction), 2)           as green_index
from {{ source('raw', 'all_capitals_h3') }}

group by city, h3_cell