import pandas as pd
import h3

# ---------------------------------------------------------------------------
# WIDE OUTPUT
# ---------------------------------------------------------------------------
# Convert the long harmonized dataframe into the final WIDE format:
#
#   h3_cell | city | datetime_utc | local_datetime
#   | o3_average | no2_average | pm25_average
#   | lat | lon | data_source (per pollutant)
# ---------------------------------------------------------------------------

def final_wide_output(harmonized, city):

    # pivot pollutant values
    wide_vals = harmonized.pivot_table(
        index=["h3_cell", "datetime_utc"],
        columns="pollutant",
        values="value"
    ).reset_index()

    wide_vals = wide_vals.rename(columns={
        "pm25": "pm25_average",
        "no2": "no2_average",
        "o3": "o3_average"
    })

    # pivot data sources
    wide_src = harmonized.pivot_table(
        index=["h3_cell", "datetime_utc"],
        columns="pollutant",
        values="data_source",
        aggfunc=lambda x: x.iloc[0]
    ).reset_index()

    wide_src = wide_src.rename(columns={
        "pm25": "pm25_source",
        "no2": "no2_source",
        "o3": "o3_source"
    })

    df = wide_vals.merge(wide_src, on=["h3_cell", "datetime_utc"])
    df["city"] = city

    # compute centroid lat/lon for plotting / BigQuery
    lats, lons = [], []
    for h in df["h3_cell"]:
        lat, lon = h3.h3_to_geo(h)
        lats.append(lat)
        lons.append(lon)

    df["lat"] = lats
    df["lon"] = lons

    df["local_datetime"] = pd.to_datetime(df["datetime_utc"])

    # consolidate into struct
    df["data_source"] = df.apply(
        lambda r: {
            "pm25": r["pm25_source"],
            "no2": r["no2_source"],
            "o3": r["o3_source"],
        },
        axis=1
    )

    return df[[
        "h3_cell",
        "city",
        "datetime_utc",
        "local_datetime",
        "o3_average",
        "no2_average",
        "pm25_average",
        "lat",
        "lon",
        "data_source"
    ]]
