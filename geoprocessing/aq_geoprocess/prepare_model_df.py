import pandas as pd

def prepare_model_df(df):
    """
    Normalize Open-Meteo hourly data into daily aggregated model dataframe.

    Input columns (from TEST parquet):
        local_datetime, lat, lon, h3_cell,
        hourly_pm2_5, hourly_nitrogen_dioxide, hourly_ozone

    Output columns:
        h3_cell
        datetime_utc
        local_datetime
        lat, lon
        pm25, no2, o3
    """

    # ------------------------------------------------------------
    # 1) Parse datetime (dayfirst=True because your data is 31/05/2025)
    # ------------------------------------------------------------
    df["local_datetime"] = pd.to_datetime(df["local_datetime"], dayfirst=True)

    # extract date for daily aggregation
    df["datetime_utc"] = df["local_datetime"].dt.date

    # ------------------------------------------------------------
    # 2) Rename pollutant columns to pipeline-standard names
    # ------------------------------------------------------------
    df = df.rename(columns={
        "hourly_pm2_5": "pm25",
        "hourly_nitrogen_dioxide": "no2",
        "hourly_ozone": "o3",
    })

    # ------------------------------------------------------------
    # 3) Aggregate hourly → daily average per H3 cell
    # ------------------------------------------------------------
    daily = (
        df.groupby(["h3_cell", "datetime_utc"])
        .agg({
            "pm25": "mean",
            "no2": "mean",
            "o3": "mean",
            "lat": "first",
            "lon": "first",
        })
        .reset_index()
    )

    # Restore a datetime column (midnight)
    daily["local_datetime"] = pd.to_datetime(daily["datetime_utc"])

    return daily
