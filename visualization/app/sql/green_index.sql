SELECT
    city,
    h3_cell,
    trees_m2,
    grassland_m2,
    cropland_m2,
    built_m2,
    bare_m2,
    water_m2,
    wetland_m2,
    -- green area components
    (trees_m2 + grassland_m2 + cropland_m2 + wetland_m2) AS green_m2,

    -- total mapped area (exclude nodata)
    (trees_m2 + grassland_m2 + cropland_m2 +
     built_m2 + bare_m2 + water_m2 + wetland_m2) AS total_m2,

    -- green fraction
    SAFE_DIVIDE(
        (trees_m2 + grassland_m2 + cropland_m2 + wetland_m2),
        (trees_m2 + grassland_m2 + cropland_m2 +
         built_m2 + bare_m2 + water_m2 + wetland_m2)
    ) AS green_index
FROM `liveable-neighbourhoods.dev_liveable_NH_raw_data.land_cover`
WHERE city = city;
