import os
import geopandas as gpd

from overture_ingestion.config import (
    CITIES_PARQUET,
    GCS_OUTPUT_BUCKET,
    GCS_OUTPUT_PREFIX,
)
from overture_ingestion.duckdb_init import init_duckdb
from overture_ingestion.query_city import query_land_cover_for_city
from overture_ingestion.gcs_utils import upload_geoparquet_to_gcs


def main():
    print("📂 Loading capital boundaries…")
    gdf = gpd.read_parquet(CITIES_PARQUET)

    sa_json = os.getenv("SERVICE_ACCOUNT_JSON")
    if not sa_json or not os.path.exists(sa_json):
        raise FileNotFoundError(f"❌ SERVICE_ACCOUNT_JSON not found at: {sa_json}")

    if not GCS_OUTPUT_BUCKET:
        raise ValueError("❌ GCS_OUTPUT_BUCKET env variable is not set")

    con = init_duckdb()

    for _, row in gdf.iterrows():
        city = row["city"]
        geom = row["geometry"]

        clean_city = city.lower().replace(" ", "_")
        filename = f"{clean_city}_landcover.parquet"

        blob_name = f"{GCS_OUTPUT_PREFIX}/{filename}"

        print(f"\n🚀 Processing city: {city}")
        print(f"📦 Will upload to: gs://{GCS_OUTPUT_BUCKET}/{blob_name}")

        gdf_city = query_land_cover_for_city(con, city, geom)

        upload_geoparquet_to_gcs(
            gdf_city,
            bucket_name=GCS_OUTPUT_BUCKET,
            blob_name=blob_name,
            service_account_json=sa_json
        )

    print("\n🎉 All cities processed & uploaded to GCS!")


if __name__ == "__main__":
    main()
