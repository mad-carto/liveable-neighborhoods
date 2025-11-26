SELECT
    h3_cell,
    city,
    lat,
    lon,
    local_datetime,
    max_temp,
    max_app_temp
FROM `liveable-neighbourhoods.dbt_dev_liveable_neighbourhoods.int_weather`
WHERE city = city
ORDER BY local_datetime;
