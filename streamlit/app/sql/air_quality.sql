SELECT
    city,
    h3_cell,
    time_utc,
    date_utc,
    pm25,
    no2,
    o3,
    aq_source,
    lat,
    lon
FROM liveable.marts.mart_h3_hourly
WHERE city = ?
ORDER BY time_utc