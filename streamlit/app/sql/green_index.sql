SELECT
    city,
    h3_cell,
    ROUND(green_fraction, 2) AS green_fraction,
    trees_m2,
    built_m2,
    water_m2,
    lat,
    lon
FROM liveable.staging.stg_esa__h3_landcover
WHERE city = ?