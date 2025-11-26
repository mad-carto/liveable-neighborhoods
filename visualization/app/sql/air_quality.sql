SELECT
    h3_cell,
    city,
    datetime_utc,
    local_datetime,
    o3_average,
    no2_average,
    pm25_average,
    lat,
    lon
FROM `liveable-neighbourhoods.dbt_dev_liveable_neighbourhoods.stg_air_quality`
WHERE city = city
ORDER BY datetime_utc;
