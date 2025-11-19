# aq_geoprocessing_pipeline.py
import gcsfs
from datetime import datetime
from aq_geoprocess.run_city import run_city


# -------------------------------------------------------------
# CONFIGURATION
# -------------------------------------------------------------
BUCKET = "liveable-nh-data-ingestion"

ESA_FOLDER = f"{BUCKET}/esa_worldcover"
OUTPUT_FOLDER = f"{BUCKET}/Geoprocessed/AQ"
H3_RES = 7


# -------------------------------------------------------------
# LIST ALL CITIES (based on ESA parquet filenames)
# -------------------------------------------------------------
def list_cities_from_esa(bucket_folder):
    """
    Reads the GCS folder and extracts city names
    from filenames like berlin.parquet, vienna.parquet, etc.
    """
    fs = gcsfs.GCSFileSystem()

    files = fs.ls(bucket_folder)

    cities = [
        f.split("/")[-1].replace(".parquet", "")
        for f in files
        if f.endswith(".parquet")
    ]

    return sorted(cities)


# -------------------------------------------------------------
# WRITE OUTPUT TO GCS
# -------------------------------------------------------------
def write_to_gcs(df, city):
    """
    Write output to GCS as:
        Geoprocessed/AQ/{city}/{DATE}.parquet
    """
    fs = gcsfs.GCSFileSystem()

    today = datetime.utcnow().strftime("%Y-%m-%d")

    output_path = f"{OUTPUT_FOLDER}/{city}/{today}.parquet"

    print(f"🔹 Writing: gs://{output_path}")

    with fs.open(output_path, "wb") as f:
        df.to_parquet(f, index=False)

    print(f"✔ Saved output to: gs://{output_path}")


# -------------------------------------------------------------
# MAIN BATCH EXECUTION
# -------------------------------------------------------------
def main():
    print("==============================================")
    print("     LIVEABLE-NH • Batch AQ Geoprocessing     ")
    print("==============================================")

    # 1. Detect all cities with ESA grids
    cities = list_cities_from_esa(ESA_FOLDER)
    print(f"🔹 Found {len(cities)} cities: {', '.join(cities)}")

    # 2. Run pipeline for each city independently
    for city in cities:
        print("----------------------------------------------")
        print(f"▶ Processing city: {city}")

        # Correct gs:// path
        esa_path = f"gs://{ESA_FOLDER}/{city}.parquet"

        try:
            df = run_city(
                city=city,
                esa_path=esa_path,
                bucket=BUCKET,
                resolution=H3_RES,
            )

            # 3. Save result
            write_to_gcs(df, city)

        except Exception as e:
            print(f"❌ ERROR processing {city}: {e}")
            print("⏭  Moving on to next city…")
            continue

    print("==============================================")
    print("✔ Batch processing complete.")
    print("==============================================")


if __name__ == "__main__":
    main()
