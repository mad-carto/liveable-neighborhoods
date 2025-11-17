import openmeteo_requests
import numpy as np

import pandas as pd
import requests_cache
from retry_requests import retry

berlin_ds = pd.read_csv('Berlin_h3_res7_centroids.csv')

# Setup the Open-Meteo API client with cache and retry on error
cache_session = requests_cache.CachedSession('.cache', expire_after = -1)
retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
openmeteo = openmeteo_requests.Client(session = retry_session)

# Make sure all required weather variables are listed here
# The order of variables in hourly or daily is important to assign them correctly below
url = "https://archive-api.open-meteo.com/v1/archive"

measurements = ["temperature_2m", "precipitation", "rain", "snowfall", "snow_depth", "relative_humidity_2m", "dew_point_2m", "surface_pressure", "cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "et0_fao_evapotranspiration", "wind_speed_10m", "wind_speed_100m", "wind_direction_10m", "wind_direction_100m", "wind_gusts_10m"]

variable_names = [ "hourly"+m for m in measurements]
ds_data = {"date": []
           , "h3_index": []
           , "lat": []
           , "lon": []}
for name in variable_names:
    ds_data[name] = []


# for c in berlin_ds:
c_lat = berlin_ds.centroid_lat[0]
c_lon = berlin_ds.centroid_lon[0]
h3_id = berlin_ds.h3_index[0]

print(f"Lat: {c_lat}, lon: {c_lon}, h3 index: {h3_id}")
params = {
    "latitude": c_lat,
    "longitude": c_lon,
    "start_date": "2025-06-01",
    "end_date": "2025-09-01",
    "hourly": measurements
}

responses = openmeteo.weather_api(url, params=params)
response = responses[0]
hourly = response.Hourly()

result_len = len(hourly.Variables(0).ValuesAsNumpy())

date_index = pd.date_range(
    start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
    end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
    freq=pd.Timedelta(seconds=hourly.Interval()),
    inclusive="left"
)
ds_data["date"].append(date_index)
ds_data["date"] = pd.DatetimeIndex(np.concatenate(ds_data["date"]))

ds_data["h3_index"].append(np.full(result_len, h3_id))
ds_data["h3_index"] = np.concatenate(ds_data["h3_index"])

ds_data["lon"].append(np.full(result_len, c_lon))
ds_data["lon"] = np.concatenate(ds_data["lon"])

ds_data["lat"].append(np.full(result_len, c_lat))
ds_data["lat"] = np.concatenate(ds_data["lat"])


for i, name in enumerate(variable_names):
    ds_data[name].append(hourly.Variables(i).ValuesAsNumpy())
    ds_data[name] = np.concatenate(ds_data[name])

df = pd.DataFrame(ds_data)
print(df.head())
