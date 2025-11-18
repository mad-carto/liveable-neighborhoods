import requests
import os
import pandas as pd
import time
import logging
from gcs_utils.gcs_utils import save_parquet_to_gcs


API_KEY = "dcbabd61610b78b70938227d709bd6efec3db88438976a7febc42c80df2b6321"

MIN_Y = 52.321491
MAX_Y = 52.705931
MIN_X = 13.066177
MAX_X = 13.774796

BASE_URL_LOCATION = "https://api.openaq.org/v3/locations"
BASE_URL_SENSOR = "https://api.openaq.org/v3/sensors"

target_names = {"NO₂ mass", "O₃ mass", "PM2.5"}

bucket_name = "liveable-nh-data-ingestion"
date_from = "2025-06-01T00:00:00Z"
date_to = "2025-09-01T00:00:00Z"
end_date = "2025-09-01"

def api_request(url, API_KEY, params=None, max_retry=5, delay=2):
    """
    Make a GET request to the OpenAQ API with retry logic.
    Handles 429 Too Many Requests with exponential backoff.

    Returns:
        JSON response as a dict if successful, otherwise empty dict.
    """
    for attempt in range(max_retry):
        resp = requests.get(url, headers={"X-API-Key": API_KEY}, params=params, timeout=10)

        if resp.status_code == 429:
            logging.warning(f"429 Too Many Requests for URL {url}, retrying in {delay}s")
            time.sleep(delay)
            delay *= 2
            continue

        if resp.status_code == 200:
            try:
                data = resp.json()
                if not isinstance(data, dict) or "results" not in data or not data["results"]:
                    logging.info(f"No data returned for URL {url} with params {params}")
                    return {}
                return data
            except ValueError:
                logging.error(f"Failed to decode JSON for URL {url}")
                return {}

        resp.raise_for_status()

    logging.error(f"Max retries reached for URL {url}")
    return {}


def get_locations(MIN_Y, MAX_Y, MIN_X, MAX_X, API_KEY, target_names):
    """
    Retrieve all locations in a bounding box from the OpenAQ API,
    collect relevant information for further processing.

    Returns:
        location_info: dict mapping location_id -> (city, location_name)
        location_coords: dict mapping location_id -> (lon, lat)
        sensor_map: dict mapping sensor_id -> location_id
    """
    params = {"bbox": f"{MIN_X},{MIN_Y},{MAX_X},{MAX_Y}"}
    data = api_request(BASE_URL_LOCATION, API_KEY, params=params)
    location_ids = {}
    location_info = {}
    location_coords = {}
    sensor_map = {}

    for loc in data.get("results", []):
        loc_id = loc["id"]
        city = loc.get("locality", "unknown")
        loc_name = loc.get("name", f"loc_{loc_id}")
        coords = loc.get("coordinates", {})
        lon = coords.get("longitude")
        lat = coords.get("latitude")

        location_info[loc_id] = {
            "city" : city,
            "loc_name" : loc_name,
            "lat" : lat,
            "lon" : lon
            }

        sensor_list = []
        for sensor in loc.get("sensors", []):
            display_name = sensor.get("parameter", {}).get("displayName")
            if display_name in target_names:
                sensor_id = sensor["id"]
                sensor_list.append(sensor_id)

        location_info[loc_id]["sensor_ids"] = sensor_list


    return location_info


def get_measures(sensor_id, location_id, loc_name, city, lat, lon, API_KEY, date_from, date_to, BASE_URL_SENSOR):

    """
    Retrieve daily measurements for a given sensor_id from OpenAQ API.
    Enriches data with location info, coordinates, and summary statistics.

    Returns:
        DataFrame with columns: city_name, location_name, X, Y,location_id,
        sensor_id, date, name, and all summary stats.
    """
    url = f"{BASE_URL_SENSOR}/{sensor_id}/days"
    params_sensor = {
        "date_from": date_from,
        "date_to": date_to,
        "limit": 100,
        "page": 1
    }
    data = api_request(url, API_KEY, params=params_sensor)
    daily_averages = []

    for item in data.get("results", []):
        summary = item.get("summary", {})
        date_day = item.get("period", {}).get("datetimeFrom", {}).get("utc")
        sensor_name = item.get("parameter", {}).get("name")
        loc_id = location_id

        if summary and date_day and sensor_name:
            daily_averages.append({
                "city_name": city,
                "location_name": loc_name,
                "lat": lat,
                "lon": lon,
                "location_id": loc_id,
                "sensor_id": sensor_id,
                "date": date_day,
                "name": sensor_name,
                **summary
            })

    return daily_averages


def measures_to_parquet(df, location_info, path):
    """
    Save each location's measurements to a separate parquet file.
    The file is named using city and location_name.

    Args:
        df: DataFrame containing all sensor measurements.
        location_info: dict mapping location_id -> (city, location_name)
        path: directory path to save parquet files

    Returns:
        None. Writes parquet files to disk.
    """
    for loc_id, group in df.groupby("location_id"):
        city, loc_name = location_info[loc_id]
        os.makedirs(path, exist_ok=True)
        outfile = f"{path}/{city}/{loc_name}-summer2025.parquet"
        group.to_parquet(outfile, index=False)
        print("Saved:", outfile, group.shape)




def get_openaq_data_bbox(MIN_Y, MAX_Y, MIN_X, MAX_X, API_KEY, date_from, date_to, BASE_URL_SENSOR, target_names):
    """
    Main function to retrieve and save OpenAQ measurements for all sensors
    in a bounding box. Uses helper functions for modularity.

    Args:
        MIN_Y, MAX_Y, MIN_X, MAX_X: bounding box coordinates
        API_KEY: OpenAQ API key
        path: output directory for parquet files

    Returns:
        None. Saves parquet files and prints info.
    """

    location_info = get_locations(MIN_Y, MAX_Y, MIN_X, MAX_X, API_KEY, target_names)

    for loc_id, values in location_info.items():
        loc_name = values.get("location_name")
        city = values.get("city")
        lat = values.get("lat")
        lon = values.get("lon")
        sensor_ids = values.get("sensor_ids")

        blob_name = f"Open_AQ/{city}/{loc_id}/{end_date}.parquet"
        location_data = []
        if city == 'Berlin':
            for sensor in sensor_ids:
                sensor_measures = get_measures(sensor, loc_id, loc_name, city, lat, lon, API_KEY, date_from, date_to, BASE_URL_SENSOR)
                location_data += sensor_measures

            df = pd.DataFrame(location_data)
            print(df.head())
            save_parquet_to_gcs(bucket=bucket_name, df=df, blob_name=blob_name)


if __name__ == "__main__":
    get_openaq_data_bbox(MIN_Y, MAX_Y, MIN_X, MAX_X, API_KEY, date_from, date_to, BASE_URL_SENSOR, target_names)
