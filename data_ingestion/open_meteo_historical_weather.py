import openmeteo_requests
import numpy as np
import os
from dotenv import load_dotenv
from gcs_utils.gcs_utils import save_parquet_to_gcs

import pandas as pd
import requests_cache
from retry_requests import retry

# Getting Env values
load_dotenv()

CITY = "Berlin"
BUCKET = os.getenv('INGESTION_BUCKET')

# Loading DS for selected city
city_df = pd.read_csv(f'{CITY}_h3_res7_centroids.csv')

API_URL = "https://archive-api.open-meteo.com/v1/archive"

# Setting params for API calls and variable names for final df
MEASUREMENTS = ["temperature_2m", "precipitation", "rain", "snowfall", "snow_depth", "relative_humidity_2m", "dew_point_2m", "surface_pressure", "cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "et0_fao_evapotranspiration", "wind_speed_10m", "wind_speed_100m", "wind_direction_10m", "wind_direction_100m", "wind_gusts_10m"]
VARIABLE_NAMES = ["hourly"+m for m in MEASUREMENTS]
START_DATE = "2025-06-01"
END_DATE = "2025-09-01"


# Setup the Open-Meteo API client with cache and retry on error
def create_openmeteo_client():
    cache_session = requests_cache.CachedSession('.cache', expire_after = -1)
    retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
    openmeteo = openmeteo_requests.Client(session = retry_session)

    return openmeteo

# Fetch Open Meteo hourly data for measures set in MEASUREMENTS and daterange set with START_DATE aand END_DATE
def fetch_hourly_weather(lat, lon, h3_id, client):
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "hourly": MEASUREMENTS
    }

    response = client.weather_api(API_URL, params=params)[0]
    hourly = response.Hourly()

    # Load response data into a df
    # #1 gets array of every hour retrieved
    date_index = pd.date_range(
        start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
        end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
        freq=pd.Timedelta(seconds=hourly.Interval()),
        inclusive="left"
    )

    # #2 set array of constants for that call (lat, lon, h3_index)
    data = {
        "date": date_index,
        "h3_index": np.full(len(date_index), h3_id),
        "lat": np.full(len(date_index), lat),
        "lon": np.full(len(date_index), lon)
    }

    # #3 write values into each column:
    for i, vname in enumerate(VARIABLE_NAMES):
        data[vname] = hourly.Variables(i).ValuesAsNumpy()

    return pd.DataFrame(data)

if __name__ == "__main__":

    client = create_openmeteo_client()

    for row in city_df.itertuples(index=False):

        print(f"\nFetching weather for H3={row.h3_index} (lat={row.centroid_lat}, lon={row.centroid_lon})")
        df = fetch_hourly_weather(row.centroid_lat, row.centroid_lon, row.h3_index, client)

        blob_name = f'Historical_weather/{CITY}/{row.h3_index}/{END_DATE}.parquet'

        save_parquet_to_gcs(BUCKET, df, blob_name=blob_name)

    print("All files uploaded.")
