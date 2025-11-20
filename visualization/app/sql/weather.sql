SELECT
    h3_cell,
    city,
    lat,
    lon,
    local_datetime,
    avg_temp,
    avg_app_temp,
    avg_precipitation,
    avg_rain,
    avg_snowfall
FROM `liveable-neighbourhoods.dbt_liveable_neighbourhoods.int_weather`
ORDER BY local_datetime;
