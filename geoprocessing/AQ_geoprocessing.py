#!/usr/bin/env python3
"""
LIVEABLE-NH — Full Air Quality Geoprocessing Pipeline

This script:
  1. Discovers all cities under gs://<bucket>/Open_AQ/
  2. For each city:
        - Loads ESA grid
        - Loads OpenAQ sensor data
        - Loads Open-Meteo AQ model data
        - Harmonizes sensor/model
        - Saves daily parquet files:
              gs://<bucket>/Geoprocessed/AQ/<city>/<YYYY-MM-DD>.parquet
"""

import gcsfs
import pandas as pd
from aq_geoprocess.run_city import run_city


# --------------------------------------------------
# CONFIG
# --------------------------------------------------
BUCKET = "liveable-nh-data-ingestion"

ESA_FOLDER = f"{BUCKET}/esa_worldcover"
OPENAQ_FOLDER = f"{BUCKET}/Open_AQ"
OUTPUT_FOLDER = f"{BUCKET}/Geoprocessed/AQ"


# --------------------------------------------------
# Discover cities from Open_AQ/<city>/
# --------------------------------------------------
def discover_cities(bucket):
    fs = gcsfs.GCSFileSystem()
    base = f"{bucket}/Open_AQ"

    print(f"\n🔍 Scanning for cities in: gs://{base}")
    entries = fs.ls(base)

    cities = []

    for e in entries:
        name = e.split("/")[-1]

        # skip root folder
        if name.lower() == "open_aq":
            continue

        # must be a directory
        if not fs.isdir(e):
            continue

        # must contain at least one parquet file
        files = fs.glob(f"{e}/*.parquet")
        if len(files) == 0:
            continue

        cities.append(name)

    print(f"🔹 Found {len(cities)} cities: {', '.join(cities) if cities else '(none)'}")
    return sorted(cities)


# --------------------------------------------------
# Daily writer
# --------------------------------------------------
def write_daily_outputs(df, city):
    fs = gcsfs.GCSFileSystem()

    df["date"] = pd.to_datetime(df["datetime_utc"]).dt.date
    days = sorted(df["date"].unique())
    city_lower = city.lower()

    print(f"📦 Writing {len(days)} daily files for {city}...")

    for day in days:
        day_df = df[df["date"] == day]
        day_str = day.isoformat()

        out_path = f"{OUTPUT_FOLDER}/{city_lower}/{day_str}.parquet"
        print(f" → Saving {city} {day_str} ({len(day_df)} rows)")

        with fs.open(out_path, "wb") as f:
            day_df.to_parquet(f, index=False)

    print(f"✔ Finished writing {city}\n")


# --------------------------------------------------
# Process one city
# --------------------------------------------------
def process_city(city):
    print("========================================")
    print(f"▶ PROCESSING CITY: {city}")
    print("========================================")

    esa_path = f"gs://{ESA_FOLDER}/{city.lower()}.parquet"

    try:
        df = run_city(
            city=city,
            esa_path=esa_path,
            bucket=BUCKET,
            resolution=7
        )
        write_daily_outputs(df, city)
        return f"✔ SUCCESS — {city}"

    except Exception as e:
        return f"❌ FAILED — {city}: {e}"


# --------------------------------------------------
# Main
# --------------------------------------------------
def main():
    cities = discover_cities(BUCKET)

    if len(cities) == 0:
        print("⚠ No cities found. Nothing to process.")
        return

    results = []
    for city in cities:
        result = process_city(city)
        results.append(result)

    print("\n========================================")
    print(" FINAL SUMMARY")
    print("========================================")
    for r in results:
        print(r)
    print("========================================")
    print("✔ Finished batch processing.")
    print("========================================")


if __name__ == "__main__":
    main()
