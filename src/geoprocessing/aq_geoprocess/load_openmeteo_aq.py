import pandas as pd
import gcsfs
import pyarrow.parquet as pq

#def load_air_quality_city(city, bucket):
def load_air_quality_city(city, bucket, mode="TEST"):
    """
    Load Open-Meteo AQ hourly data.

    Expected TEST structure:
        Open_meteo/TEST/{city_lower}/{end_date}/{h3_cell}.parquet
    """

    city_lower = city.lower()  # <-- IMPORTANT FIX

    fs = gcsfs.GCSFileSystem()

    # Correct path
    #city_folder = f"{bucket}/Open_meteo/{city_lower}"

    #run this for test mode
    city_folder = f"{bucket}/Open_meteo/{mode}/{city_lower}"

    print(f"🔹 Looking for Open-Meteo AQ in: gs://{city_folder}")

    # ------------------------------------------------------------------
    # 1) List available date folders
    # ------------------------------------------------------------------
    try:
        date_folders = fs.ls(city_folder)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"❌ Open-Meteo AQ folder not found for city '{city}' at: {city_folder}"
        )

    if not date_folders:
        raise ValueError(f"❌ No date folders under: {city_folder}")

    # Use FIRST date folder (in TEST this is 2025-09-01)
    end_date_folder = date_folders[0]
    print(f"   → Found date folder: {end_date_folder}")

    # ------------------------------------------------------------------
    # 2) Read each H3 file
    # ------------------------------------------------------------------
    files = fs.glob(f"{end_date_folder}/*.parquet")
    if not files:
        raise ValueError(f"❌ No parquet files found inside: {end_date_folder}")

    print(f"   → Found {len(files)} H3 parquet files")

    all_parts = []

    for fpath in files:
        h3_cell = fpath.split("/")[-1].replace(".parquet", "")
        with fs.open(fpath, "rb") as f:
            df = pq.read_table(f).to_pandas()

        df["h3_cell"] = h3_cell
        df["city"] = city

        # Normalize timestamps
        df = df.rename(columns={"time": "datetime_utc"})

        all_parts.append(df)

    # Merge all H3 cells
    df_all = pd.concat(all_parts, ignore_index=True)

    return df_all
