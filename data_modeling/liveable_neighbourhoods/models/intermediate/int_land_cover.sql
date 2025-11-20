{{ config(materialized='table') }}

SELECT
    city,
    h3_cell,
    -- Green area components
    (trees_m2
     + grassland_m2
     + cropland_m2
     + wetland_m2) AS green_m2,
    -- Total mapped area (excluding nodata)
    (trees_m2
     + grassland_m2
     + cropland_m2
     + built_m2
     + bare_m2
     + water_m2
     + wetland_m2) AS total_m2,
    -- Fraction green
    SAFE_DIVIDE(
        (trees_m2 + grassland_m2 + cropland_m2 + wetland_m2),
        (trees_m2 + grassland_m2 + cropland_m2 +
         built_m2 + bare_m2 + water_m2 + wetland_m2)
    ) AS green_index
FROM
{{ ref('stg_land_cover') }}
