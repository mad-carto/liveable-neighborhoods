import pandas as pd
import gcsfs
from datetime import datetime
from aq_geoprocess.run_city import run_city


CITY = "Berlin"
BUCKET = "liveable-nh-data-ingestion"

ESA_PATH = f"gs://{BUCKET}/esa_worldcover/berlin.parquet"
TEST_OUTPUT_PATH = f"gs://{BUCKET}/Geoprocessed/Test"


def test_berlin_live_pipeline():
    print("===================================================")
    print(" LIVE TEST: Berlin AQ Geoprocessing against GCS ")
    print("===================================================")
    print(f"City: {CITY}")
    print(f"Reading ESA grid from: {ESA_PATH}")
    print(f"Using bucket: {BUCKET}")

    # ---------------- RUN THE PIPELINE ----------------
    df = run_city(
        city=CITY,
        esa_path=ESA_PATH,
        bucket=BUCKET,
        resolution=7
    )

    # ---------------- ASSERTIONS ----------------------
    assert isinstance(df, pd.DataFrame)
    assert len(df) > 0, "Pipeline returned an empty dataframe"

    required_cols = [
        "h3_cell", "city", "datetime_utc", "local_datetime",
        "o3_average", "no2_average", "pm25_average",
        "lat", "lon", "data_source"
    ]
    for col in required_cols:
        assert col in df.columns, f"Missing column: {col}"

    assert df["city"].unique().tolist() == ["Berlin"]
    assert df["lat"].notna().all()
    assert df["lon"].notna().all()

    print("✔ Pipeline executed successfully.")
    print(f"✔ Rows: {len(df)}")

    # ---------------- WRITE OUTPUT TO GCS -------------
    fs = gcsfs.GCSFileSystem()
    today = datetime.utcnow().strftime("%Y-%m-%d")
    output_path = f"{TEST_OUTPUT_PATH}/{CITY}/{today}.parquet"

    print(f"Saving test output to: gs://{output_path}")

    with fs.open(output_path, "wb") as f:
        df.to_parquet(f, index=False)

    assert fs.exists(output_path), "Output file not written to GCS!"

    print("✔ Test results saved to GCS.")
    print("===================================================")


# ---------------------------------------------------------
# Allow the file to run as a standalone Python script
# ---------------------------------------------------------
if __name__ == "__main__":
    test_berlin_live_pipeline()
