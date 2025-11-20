import os
from datetime import datetime

import pandas as pd
import geopandas as gpd

from google.cloud import storage

# Import functions from your main script
from open_meteo import (
    create_openmeteo_client,
    list_cities_in_bucket,
    load_city_geoparquet,
    fetch_hourly_weather,
    END_DATE
)

from gcs_utils.gcs_utils import save_parquet_to_gcs


# BUCKET = os.getenv("BUCKET")
# ESA_PREFIX = os.getenv("ESA_PREFIX")
BUCKET = "liveable-nh-data-ingestion"
ESA_PREFIX = "esa_worldcover/"

def test_single_city():
    print("\n🔍 Testing ingestion for FIRST city only...\n")
    print()

    # 1. Load cities
    cities = list_cities_in_bucket(BUCKET)
    print("Cities detected:", cities)
    print()

    if not cities:
        raise RuntimeError("❌ No cities found in bucket!")

    # 2. Take Berlin
    test_city = cities[4]
    print(f"\n🏙  Testing city: {test_city}")
    print()

    # 3. Load the geoparquet for the city
    city_df = load_city_geoparquet(BUCKET, test_city)
    print(f"Loaded {len(city_df)} H3 cells")
    print()

    # # 4. Pick the first H3 cell
    # row = city_df.iloc[0]
    # h3_id = row["h3_cell"]
    # lat = row["centroid_lat"]
    # lon = row["centroid_lon"]

    # 4. Test for all cells

    for row in city_df.itertuples(index=False):

        h3_id = row.h3_cell
        lat = row.centroid_lat
        lon = row.centroid_lon

        print(f"\n📡 Testing API for H3 Cell:")
        print(f"H3 = {h3_id}")
        print(f"Lat, Lon = {lat}, {lon}")
        print(f"Full range → saved under: {END_DATE}")
        print()

        # 5. Create API client
        client = create_openmeteo_client()

        # 6. Make the request using the FULL DATE RANGE
        # df = fetch_hourly_weather(
        #     url="https://air-quality-api.open-meteo.com/v1/air-quality",
        #     measures=["pm2_5", "nitrogen_dioxide", "ozone"],
        #     variable_names=[
        #         "hourly_pm2_5",
        #         "hourly_nitrogen_dioxide",
        #         "hourly_ozone"
        #     ],
        #     lat=lat,
        #     lon=lon,
        #     h3_id=h3_id,
        #     client=client
        # )

        df = fetch_hourly_weather(
            url="https://archive-api.open-meteo.com/v1/archive",
            measures=[
    "temperature_2m", "apparent_temperature", "precipitation", "rain",
    "snowfall", "snow_depth", "relative_humidity_2m", "dew_point_2m",
    "surface_pressure", "cloud_cover", "cloud_cover_low", "cloud_cover_mid",
    "cloud_cover_high", "et0_fao_evapotranspiration", "wind_speed_10m",
    "wind_speed_100m", "wind_direction_10m", "wind_direction_100m",
    "wind_gusts_10m"
],
            variable_names=[
    "hourly_temperature_2m", "hourly_apparent_temperature", "hourly_precipitation", "hourly_rain",
    "hourly_snowfall", "hourly_snow_depth", "hourly_relative_humidity_2m", "hourly_dew_point_2m",
    "hourly_surface_pressure", "hourly_cloud_cover", "hourly_cloud_cover_low", "hourly_cloud_cover_mid",
    "hourly_cloud_cover_high", "hourly_et0_fao_evapotranspiration", "hourly_wind_speed_10m",
    "hourly_wind_speed_100m", "hourly_wind_direction_10m", "hourly_wind_direction_100m",
    "hourly_wind_gusts_10m"
],
            city=test_city,
            lat=lat,
            lon=lon,
            h3_id=h3_id,
            client=client
        )

        # 7. Inspect dataframe
        print("\n📄 DataFrame preview:")
        print(df.head())
        print("\nColumns:", df.columns.tolist())
        print()

        # 8. Upload to a TEST folder
        # blob = f"Open_meteo/Air_quality/{test_city}/{END_DATE}/{h3_id}.parquet"
        blob = f"Open_meteo/Historical_weather/{test_city}/{END_DATE}/{h3_id}.parquet"

        print(f"\n🚀 Uploading test parquet to: {blob}")
        save_parquet_to_gcs(BUCKET, df, blob)

        print("\n✅ Test completed successfully!")


if __name__ == "__main__":
    test_single_city()
