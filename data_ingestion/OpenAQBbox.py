import requests
import os
import pandas as pd
import time


API_KEY = "dcbabd61610b78b70938227d709bd6efec3db88438976a7febc42c80df2b6321"

MIN_Y = 52.321491
MAX_Y = 52.705931
MIN_X = 13.066177
MAX_X = 13.774796

def get_openaq_data_bbox(MIN_Y:str, MAX_Y:str, MIN_X:str, MAX_X:str, API_KEY:str, path:str):
    BASE_URL_LOCATION = "https://api.openaq.org/v3/locations"
    BASE_URL_SENSOR = "https://api.openaq.org/v3/sensors"

    headers = {"X-API-Key": API_KEY}

    params = {"bbox": f"{MIN_X},{MIN_Y},{MAX_X},{MAX_Y}"}

    resp = requests.get(BASE_URL_LOCATION, headers=headers, params=params)
    resp.raise_for_status()
    locations_data = resp.json()

    target_names = {"NO₂ mass", "O₃ mass", "PM2.5"}
    sensor_ids = []
    location_ids = {}
    location_info = {}

    # Get sensors ID from the location
    for loc in locations_data["results"]:
        loc_id = loc["id"]
        city = loc.get("locality", "unknown")
        loc_name = loc.get("name", f"loc_{loc_id}")
        location_info[loc_id] = (city, loc_name)
        for sensor in loc.get("sensors", []):
            display_name = sensor.get("parameter", {}).get("displayName")
            if display_name in target_names:
                sensor_ids.append(sensor["id"])
                location_ids[sensor["id"]] = loc_id

    # Daily measures request
    date_from = "2025-06-01T00:00:00Z"
    date_to = "2025-09-01T00:00:00Z"
    daily_averages = []
    max_retry = 5
    delay = 2
    for sensor_id in sensor_ids:
        url_agg = f"{BASE_URL_SENSOR}/{sensor_id}/days"
        params_sensor = {
            "date_to": date_to,
            "date_from": date_from,
            "limit": 100,
            "page": 1
        }


        for attempt in range(max_retry):
            resp = requests.get(url_agg, headers=headers, params=params_sensor, timeout=10)

            # Si 429 → attente + retry
            if resp.status_code == 429:
                time.sleep(delay)
                delay *= 2
                continue

            # Si 200 → OK, on sort
            if resp.status_code == 200:
                break

            # Autres codes → raise l'erreur immédiatement
            resp.raise_for_status()

        data = resp.json()

        if not isinstance(data, dict) or "results" not in data:
            return []

        for item in data["results"]:
            summary = item.get("summary", {})
            date_day = item.get("period", {}).get("datetimeFrom", {}).get("utc")
            sensor_name = item.get("parameter", {}).get("name")

            if summary and date_day and sensor_name:
                daily_averages.append({
                    "location_id": location_ids[sensor_id],
                    "sensor_id": sensor_id,
                    "date": date_day,
                    "name": sensor_name,
                    **summary
                })

    df = pd.DataFrame(daily_averages)

    for loc_id, group in df.groupby("location_id"):
        city, loc_name = location_info[loc_id]
        outfile = f"{path}/{city}-{loc_name}-summer2025.parquet"
        group.to_parquet(outfile, index=False)
        print("Saved:", outfile, group.shape)

    print("Saved parquet:", df.shape)

path = "/Users/juliengaudemer/Downloads"

get_openaq_data_bbox(MIN_Y, MAX_Y, MIN_X, MAX_X, API_KEY, path)
