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
FROM `liveable-neighbourhoods.liveable_NH_raw_data.air_quality`
ORDER BY datetime_utc;
