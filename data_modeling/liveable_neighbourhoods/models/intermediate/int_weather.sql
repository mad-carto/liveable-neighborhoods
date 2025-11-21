{{ config(materialized='table') }}

select
h3_cell
, city
, lat
, lon
, extract(date from local_datetime) as local_datetime

, avg(hourly_temperature_2m) as avg_temp
, max(hourly_temperature_2m) as max_temp
, min(hourly_temperature_2m) as min_temp

, avg(hourly_apparent_temperature) as avg_app_temp
, max(hourly_temperature_2m) as max_app_temp
, min(hourly_temperature_2m) as min_app_temp

, avg(hourly_precipitation) as avg_precipitation
, max(hourly_precipitation) as max_precipitation
, min(hourly_precipitation) as min_precipitation

, avg(hourly_rain) as avg_rain
, max(hourly_rain) as max_rain
, min(hourly_rain) as min_rain

, avg(hourly_snowfall) as avg_snowfall
, max(hourly_snowfall) as max_snowfall
, min(hourly_snowfall) as min_snowfall

, avg(hourly_snow_depth) as avg_snow_depth
, max(hourly_snow_depth) as max_snow_depth
, min(hourly_snow_depth) as min_snow_depth

, avg(hourly_relative_humidity_2m) as avg_relative_humidity
, max(hourly_relative_humidity_2m) as max_relative_humidity
, min(hourly_relative_humidity_2m) as min_relative_humidity

, avg(hourly_dew_point_2m) as avg_dew_point
, max(hourly_dew_point_2m) as max_dew_point
, min(hourly_dew_point_2m) as min_dew_point

, avg(hourly_surface_pressure) as avg_pressure
, max(hourly_surface_pressure) as max_pressure
, min(hourly_surface_pressure) as min_pressure

, avg(hourly_cloud_cover) as avg_cloud_cover
, max(hourly_cloud_cover) as max_cloud_cover
, min(hourly_cloud_cover) as min_cloud_cover

, avg(hourly_cloud_cover_low) as avg_cloud_cover_low
, max(hourly_cloud_cover_low) as max_cloud_cover_low
, min(hourly_cloud_cover_low) as min_cloud_cover_low

, avg(hourly_cloud_cover_mid) as avg_cloud_cover_mid
, max(hourly_cloud_cover_mid) as max_cloud_cover_mid
, min(hourly_cloud_cover_mid) as min_cloud_cover_mid

, avg(hourly_cloud_cover_high) as avg_cloud_cover_high
, max(hourly_cloud_cover_high) as max_cloud_cover_high
, min(hourly_cloud_cover_high) as min_cloud_cover_high

, avg(hourly_et0_fao_evapotranspiration) as avg_evapotranspiration
, max(hourly_et0_fao_evapotranspiration) as max_evapotranspiration
, min(hourly_et0_fao_evapotranspiration) as min_evapotranspiration

, avg(hourly_wind_speed_10m) as avg_wind_speed_10
, max(hourly_wind_speed_10m) as max_wind_speed_10
, min(hourly_wind_speed_10m) as min_wind_speed_10

, avg(hourly_wind_speed_100m) as avg_wind_speed_100
, max(hourly_wind_speed_100m) as max_wind_speed_100
, min(hourly_wind_speed_100m) as min_wind_speed_100

, avg(hourly_wind_direction_10m) as avg_wind_dir_10
, max(hourly_wind_direction_10m) as max_wind_dir_10
, min(hourly_wind_direction_10m) as min_wind_dir_10

, avg(hourly_wind_direction_100m) as avg_wind_dir_100
, max(hourly_wind_direction_100m) as max_wind_dir_100
, min(hourly_wind_direction_100m) as min_wind_dir_100

, avg(hourly_wind_gusts_10m) as avg_wind_gusts_10
, max(hourly_wind_gusts_10m) as max_wind_gusts_10
, min(hourly_wind_gusts_10m) as min_wind_gusts_10


from {{ ref('stg_weather') }}

group by 1,2,3,4,5
