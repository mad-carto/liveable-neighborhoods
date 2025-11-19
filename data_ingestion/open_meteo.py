import openmeteo_requests
import numpy as np
import pandas as pd
import geopandas as gpd
import pytz

from datetime import datetime, timedelta
from google.cloud import storage
import requests_cache
from retry_requests import retry

from gcs_utils.gcs_utils import save_parquet_to_gcs


# -----------------------------------------------------
# CONFIGURATION
# -----------------------------------------------------
BUCKET = "liveable-nh-data-ingestion"
ESA_PREFIX = "esa_worldcover/"

HISTORICAL_API_URL = "https://archive-api.open-meteo.com/v1/archive"
AQ_API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

START_DATE = "2025-06-01"
END_DATE   = "2025-09-01"

# Weather variable names
MEASUREMENTS = [
    "temperature_2m", "apparent_temperature", "precipitation", "rain",
    "snowfall", "snow_depth", "relative_humidity_2m", "dew_point_2m",
    "surface_pressure", "cloud_cover", "cloud_cover_low", "cloud_cover_mid",
    "cloud_cover_high", "et0_fao_evapotranspiration", "wind_speed_10m",
    "wind_speed_100m", "wind_direction_10m", "wind_direction_100m",
    "wind_gusts_10m"
]

AQ_MEASURES = ["pm2_5", "nitrogen_dioxide", "ozone"]

MEASURES_VARIABLES = ["hourly" + m for m in MEASUREMENTS]
AQ_VARIABLES       = ["hourly" + m for m in AQ_MEASURES]


# -----------------------------------------------------
# CLIENT INITIALIZATION
# -----------------------------------------------------
def create_openmeteo_client():
    """Caching and retrying client."""
    cache_session = requests_cache.CachedSession(".cache", expire_after=-1)
    retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
    return openmeteo_requests.Client(session=retry_session)


# -----------------------------------------------------
# LIST CITIES IN BUCKET
# -----------------------------------------------------
def list_cities_in_bucket(bucket_name):
    """Return all city names based on parquet filenames."""
    client = storage.Client()
    blobs = client.list_blobs(bucket_name, prefix=ESA_PREFIX)

    cities = []
    for blob in blobs:
        if blob.name.endswith(".parquet"):
            cities.append(blob.name.split("/")[-1].replace(".parquet", ""))

    return cities


# -----------------------------------------------------
# LOAD CITY GEOPARQUET + CENTROIDS
# -----------------------------------------------------
def load_city_geoparquet(bucket_name, city):
    """
    Loads city geometry with the H3 cell ID and computes centroid lat/lon.
    Assumes file stored at: gs://bucket/esa_worldcover/{city}.parquet
    """
    path = f"gs://{bucket_name}/{ESA_PREFIX}{city}.parquet"

    gdf = gpd.read_parquet(path)

    # Ensure geographic CRS
    if gdf.crs != "EPSG:4326":
        gdf = gdf.to_crs("EPSG:4326")

    # Compute centroids (safe, using correct projection)
    gdf["centroid"] = gdf.geometry.to_crs(3857).centroid.to_crs(4326)
    gdf["centroid_lat"] = gdf["centroid"].y
    gdf["centroid_lon"] = gdf["centroid"].x

    # Ensure required H3 column exists
    if "h3_cell" not in gdf.columns:
        raise ValueError(
            f"ERROR: parquet for {city} is missing 'h3_cell'. Columns: {gdf.columns}"
        )

    return gdf[["h3_cell", "centroid_lat", "centroid_lon"]]


# -----------------------------------------------------
# FETCH WEATHER / AIR QUALITY FOR FULL RANGE
# -----------------------------------------------------
def fetch_hourly_weather(url, measures, variable_names, lat, lon, h3_id, client):
    """
    Fetches the full time range: START_DATE → END_DATE.
    Adds utc_datetime and local_datetime.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "hourly": measures
    }

    response = client.weather_api(url, params=params)[0]
    hourly = response.Hourly()
    #!!!!!!!!!!!! this is currently not working
    # if you manage to fix the conversion to the local data that would be awesome
    # Local timezone for city
    local_tz = response.Timezone()
    local_zone = pytz.timezone(local_tz)

    # Time index
    date_index = pd.date_range(
        start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
        end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
        freq=pd.Timedelta(seconds=hourly.Interval()),
        inclusive="left"
    )

    df = pd.DataFrame({
        "utc_datetime": date_index,
        "h3_cell": h3_id,
        "lat": lat,
        "lon": lon,
    })

    df["local_datetime"] = df["utc_datetime"].dt.tz_convert(local_zone)

    # Variables
    for i, vname in enumerate(variable_names):
        df[vname] = hourly.Variables(i).ValuesAsNumpy()

    return df


# -----------------------------------------------------
# MAIN INGESTION LOOP
# -----------------------------------------------------
if __name__ == "__main__":
    client = create_openmeteo_client()

    cities = list_cities_in_bucket(BUCKET)
    print("Found cities:", cities)

    for city in cities:
        print(f"\n=== Processing city: {city} ===")

        city_df = load_city_geoparquet(BUCKET, city)

        for row in city_df.itertuples(index=False):

            print(f"→ City={city}, H3={row.h3_cell}")

            # ===========================
            # Historical Weather
            # ===========================
            df_weather = fetch_hourly_weather(
                HISTORICAL_API_URL,
                MEASUREMENTS,
                MEASURES_VARIABLES,
                row.centroid_lat,
                row.centroid_lon,
                row.h3_cell,
                client
            )

            blob_weather = (
                f"Open_meteo/Historical_weather/"
                f"{city}/{END_DATE}/{row.h3_cell}.parquet"
            )
            save_parquet_to_gcs(BUCKET, df_weather, blob_weather)

            # ===========================
            # Air Quality
            # ===========================
            df_air = fetch_hourly_weather(
                AQ_API_URL,
                AQ_MEASURES,
                AQ_VARIABLES,
                row.centroid_lat,
                row.centroid_lon,
                row.h3_cell,
                client
            )

            blob_air = (
                f"Open_meteo/Air_quality/"
                f"{city}/{END_DATE}/{row.h3_cell}.parquet"
            )
            save_parquet_to_gcs(BUCKET, df_air, blob_air)

    print("\nAll files uploaded successfully.")
