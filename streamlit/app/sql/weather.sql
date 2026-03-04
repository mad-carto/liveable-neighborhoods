SELECT
    city,
    h3_cell,
    time_utc,
    date_utc,
    temperature_2m,
    apparent_temperature,
    relative_humidity_2m,
    lat,
    lon
FROM liveable.marts.mart_h3_hourly
WHERE city = ?
ORDER BY time_utc