import pandas as pd

def preprocess_openaq(df):
    """
    Clean and standardize OpenAQ format.
    """

    # pollutant column already renamed in loader: name → pollutant
    # avg renamed to value

    keep = [
        "date",
        "pollutant",     # pm25 / no2 / o3
        "value",
        "lat", "lon",
        "h3_cell",
        "sensor_id",      # exists
        "location_id",    # exists
        "location_name",  # exists
        "city"
    ]

    # keep only columns that actually exist
    keep = [c for c in keep if c in df.columns]

    df = df[keep]

    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])

    return df
