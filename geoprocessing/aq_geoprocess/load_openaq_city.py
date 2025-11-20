import pandas as pd
import gcsfs
import pyarrow.parquet as pq
from h3 import geo_to_h3

def load_openaq_city(city, bucket, resolution):
    """
    Load OpenAQ city data in long format.
    Expected columns include X, Y (lon/lat), date, name (pollutant), avg (value).
    """

    fs = gcsfs.GCSFileSystem()

    base = f"{bucket}/Open_AQ"
    pattern = f"{base}/{city}/*.parquet"
    files = fs.glob(pattern)

    if not files:
        raise FileNotFoundError(f"No OpenAQ files found for {city}")

    all_parts = []

    for filepath in files:
        with fs.open(filepath, "rb") as f:
            df = pq.read_table(f).to_pandas()

        # Debug
        print("\n[DEBUG OPENAQ] Loaded:", filepath)
        print("[DEBUG OPENAQ] Columns:", df.columns.tolist())

        # Rename coordinates
        df["lon"] = df["X"].astype(float)
        df["lat"] = df["Y"].astype(float)

        # H3 cell assignment
        df["h3_cell"] = df.apply(
            lambda row: geo_to_h3(row["lat"], row["lon"], resolution),
            axis=1
        )

        df["city"] = city

        # pollutant name is in column "name"
        df = df.rename(columns={"name": "pollutant", "avg": "value"})

        all_parts.append(df)

    return pd.concat(all_parts, ignore_index=True)
