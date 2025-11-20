{{ config(materialized='table') }}

select
h3_cell
, city
, lat
, lon
, extract(date from local_datetime) as local_datetime
, avg(hourly_temperature_2m) as avg_temp
, avg(hourly_apparent_temperature) as avg_app_temp
, avg(hourly_precipitation) as avg_precipitation
, avg(hourly_rain) as avg_rain
, avg(hourly_snowfall) as avg_snowfall
, avg(hourly_snow_depth) as avg_snow_depth
, avg(hourly_relative_humidity_2m) as avg_relative humidity
, avg(hourly_dew_point_2m) as avg_dew_point
, avg(hourly_surface_pressure) as avg_pressure
, avg(hourly_cloud_cover) as avg_cloud_cover
, avg(hourly_cloud_cover_low) as avg_cloud_cover_low
, avg(hourly_cloud_cover_mid) as avg_cloud_cover_mid
, avg(hourly_cloud_cover_high) as avg_cloud_cover_high
, avg(hourly_et0_fao_evapotranspiration) as avg_evapotranspiration
, avg(hourly_wind_speed_10m) as avg_wind_speed_10
, avg(hourly_wind_speed_100m) as avg_wind_speed_100
, avg(hourly_wind_direction_10m) as avg_wind_dir_10
, avg(hourly_wind_direction_100m) as avg_wind_dir_100
, avg(hourly_wind_gusts_10m) as avg_wind_gusts_10

from {{ ref('stg_weather') }}

group by 1,2,3,4,5
