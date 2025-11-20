import pandas as pd
import numpy as np
from h3 import h3
from math import radians, sin, cos, sqrt, atan2


# ------------------------------------------------------------
# Haversine distance calculation (meters)
# ------------------------------------------------------------
def haversine(lat1, lon1, lat2, lon2):
    R = 6371000  # Earth radius in meters
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    )
    return 2 * R * atan2(sqrt(a), sqrt(1 - a))


# ------------------------------------------------------------
# Compute weighted average from neighbors
# ------------------------------------------------------------
def distance_weighted_average(target_lat, target_lon, df):
    """
    df must contain: lat, lon, value
    """
    df = df.copy()

    df["distance"] = df.apply(
        lambda r: haversine(target_lat, target_lon, r["lat"], r["lon"]), axis=1
    )

    # Avoid division by zero
    df["weight"] = 1 / (df["distance"] + 1)

    return np.average(df["value"], weights=df["weight"])


# ------------------------------------------------------------
# MAIN HARMONIZATION FUNCTION
# ------------------------------------------------------------
def harmonize(city_hexes, boundary_cells, pollutants, dates, sensor_df, model_df):
    """
    Produces LONG format output:

        h3_cell
        city
        datetime_utc
        pollutant
        value
        lat, lon
        data_source ∈ {sensor, neighbor, model, missing}
    """

    rows = []

    # --------------------------------------------------------
    # Precompute centroids for H3 cells
    # --------------------------------------------------------
    centroids = {}

    for cell in city_hexes:
        df_match = model_df[model_df["h3_cell"] == cell]
        if len(df_match) > 0:
            centroids[cell] = (
                df_match.iloc[0]["lat"],
                df_match.iloc[0]["lon"],
            )
        else:
            # fallback: compute from H3 hex
            centroids[cell] = h3.h3_to_geo(cell)

    # --------------------------------------------------------
    # Harmonization loop
    # --------------------------------------------------------
    for date in dates:
        model_day = model_df[model_df["datetime_utc"] == date]

        for cell in city_hexes:
            lat0, lon0 = centroids[cell]

            # Sensors inside this H3 cell
            sensors_in_cell = sensor_df[
                (sensor_df["h3_cell"] == cell) &
                (sensor_df["date"] == date)
            ]

            # Precompute ring-1 neighbors
            neighbours = list(h3.k_ring(cell, 1))
            if cell in neighbours:
                neighbours.remove(cell)

            for pollutant in pollutants:

                # --------------------------------------------------------
                # CASE 1 — Sensor inside this hex
                # --------------------------------------------------------
                df_p = sensors_in_cell[sensors_in_cell["pollutant"] == pollutant]

                if len(df_p) > 0:
                    value = df_p["value"].mean()
                    data_source = "sensor"

                else:
                    # --------------------------------------------------------
                    # SPECIAL CASE: BOUNDARY CELLS ALWAYS USE MODEL FALLBACK
                    # --------------------------------------------------------
                    if cell in boundary_cells:
                        df_model = model_day[model_day["h3_cell"] == cell]

                        if len(df_model) > 0:
                            value = df_model.iloc[0][pollutant]
                            data_source = "model"
                        else:
                            value = np.nan
                            data_source = "missing"

                    else:
                        # ----------------------------------------------------
                        # CASE 2 — Look in ring-1 neighbors (interior only)
                        # ----------------------------------------------------
                        neigh_df = sensor_df[
                            (sensor_df["h3_cell"].isin(neighbours)) &
                            (sensor_df["pollutant"] == pollutant) &
                            (sensor_df["date"] == date)
                        ]

                        if len(neigh_df) > 0:
                            value = distance_weighted_average(lat0, lon0, neigh_df)
                            data_source = "neighbor"

                        else:
                            # ------------------------------------------------
                            # CASE 3 — Model fallback
                            # ------------------------------------------------
                            df_model = model_day[model_day["h3_cell"] == cell]

                            if len(df_model) > 0:
                                value = df_model.iloc[0][pollutant]
                                data_source = "model"
                            else:
                                value = np.nan
                                data_source = "missing"

                # Store result
                rows.append({
                    "h3_cell": cell,
                    "city": sensor_df["city"].iloc[0] if len(sensor_df) else None,
                    "datetime_utc": date,
                    "pollutant": pollutant,
                    "value": value,
                    "lat": lat0,
                    "lon": lon0,
                    "data_source": data_source,
                })

    return pd.DataFrame(rows)
