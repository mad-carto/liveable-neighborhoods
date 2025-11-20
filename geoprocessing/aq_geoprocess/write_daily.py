import gcsfs
import pandas as pd

def write_daily_outputs(df, city, bucket_base_path):
    """
    Write one parquet per day:

        gs://<bucket>/Geoprocessed/AQ/<city>/<YYYY-MM-DD>.parquet
    """

    fs = gcsfs.GCSFileSystem()

    # Normalize: city folder in lowercase
    city_lower = city.lower()

    # Convert datetime column to date only
    df["date"] = pd.to_datetime(df["datetime_utc"]).dt.date

    # Discover all unique days in the dataset
    days = sorted(df["date"].unique())

    print(f"📦 Writing {len(days)} daily files for {city}...")

    for day in days:
        day_df = df[df["date"] == day]
        iso_day = day.isoformat()

        output_path = (
            f"{bucket_base_path}/Geoprocessed/AQ/{city_lower}/{iso_day}.parquet"
        )

        print(f" → Saving {city} {iso_day} ({len(day_df)} rows)")
        with fs.open(output_path, "wb") as f:
            day_df.to_parquet(f, index=False)

    print(f"✔ Daily files for {city} written successfully.")
