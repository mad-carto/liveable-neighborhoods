from aq_geoprocess.load_city_grid import load_city_grid
from aq_geoprocess.load_openaq_city import load_openaq_city
from aq_geoprocess.preprocess_openaq import preprocess_openaq
from aq_geoprocess.load_openmeteo_aq import load_air_quality_city
from aq_geoprocess.prepare_model_df import prepare_model_df
from aq_geoprocess.harmonize import harmonize
from aq_geoprocess.finalize_wide_output import final_wide_output

# ---------------------------------------------------------------------------
# FULL PIPELINE ENTRYPOINT
# ---------------------------------------------------------------------------
# Runs:
#   1) Load ESA H3 grid
#   2) Load OpenAQ sensor points
#   3) Load Open-Meteo hourly data
#   4) Harmonization
#   5) Convert to final wide format
#
# Returns a dataframe with the final per-day per-city AQ output.
# (Writing to GCS happens outside this file.)
# ---------------------------------------------------------------------------

def run_city(city, esa_path, bucket="liveable-nh-data-ingestion", resolution=7):

    # 1) ESA grid
    city_hexes, boundary_cells = load_city_grid(esa_path)

    # 2) OpenAQ
    raw_oa = load_openaq_city(city, bucket, resolution)
    sensor_df = preprocess_openaq(raw_oa)

    # 3) Open-Meteo
    om_hourly = load_air_quality_city(city, bucket)
    model_df = prepare_model_df(om_hourly)

    pollutants = ["pm25", "no2", "o3"]
    dates = sorted(model_df["datetime_utc"].unique())

    # 4) Harmonization (long)
    df_long = harmonize(
        city_hexes, boundary_cells,
        pollutants, dates,
        sensor_df, model_df
    )

    # 5) Final wide format
    df_wide = final_wide_output(df_long, city)

    return df_wide
