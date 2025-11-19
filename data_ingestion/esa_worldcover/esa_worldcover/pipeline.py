import geopandas as gpd
from pathlib import Path

from esa_worldcover.config import (
    CITIES_PARQUET,
    LOCAL_OUTPUT,
    H3_RES,
    GCS_OUTPUT_PREFIX
)
from esa_worldcover.stac import query_worldcover_items
from esa_worldcover.utils.utils_raster import download_and_clip_worldcover
from esa_worldcover.compute_city import compute_h3_areas_for_city
from esa_worldcover.utils.utils_gcs import upload_file


# --------------------------------------------------------
# Buffers
# --------------------------------------------------------
RASTER_BUFFER_DEG = 0.006   # ~650 m
H3_BUFFER_DEG = 0.005       # ~550 m


def process_city(row):
    city_name = row["city"] if "city" in row else row["name"]
    geom = row.geometry

    print(f"\n🏙  Processing: {city_name}")

    clipped_path = None
    tmp_dir = None
    local_path = None

    try:
        # --------------------------------------------------------
        # Query tiles
        # --------------------------------------------------------
        items = query_worldcover_items(geom)
        if not items:
            print(f"❌ No WorldCover tiles for {city_name}")
            return

        # Temp directory for clipped raster
        tmp_dir = LOCAL_OUTPUT / "tmp" / city_name
        tmp_dir.mkdir(parents=True, exist_ok=True)

        # --------------------------------------------------------
        # Raster clipping geometry
        # --------------------------------------------------------
        clipping_geom = geom.buffer(RASTER_BUFFER_DEG)

        # Clip raster
        clipped_path = download_and_clip_worldcover(items, clipping_geom, tmp_dir)

        # --------------------------------------------------------
        # H3 polyfill geometry
        # --------------------------------------------------------
        h3_geom = geom.buffer(H3_BUFFER_DEG)

        # Compute H3 LC areas
        df = compute_h3_areas_for_city(
            city_name=city_name,
            raster_path=clipped_path,
            city_geom=h3_geom,
            h3_resolution=H3_RES,
        )

        # --------------------------------------------------------
        # Save local GeoParquet
        # --------------------------------------------------------
        local_path = LOCAL_OUTPUT / f"{city_name.lower().replace(' ', '_')}.parquet"
        df.to_parquet(local_path, engine="pyarrow")
        print(f"📁 Saved locally: {local_path}")

        # --------------------------------------------------------
        # Upload to GCS
        # --------------------------------------------------------
        remote_path = f"{GCS_OUTPUT_PREFIX}/{local_path.name}"
        upload_file(local_path, remote_path)
        print(f"☁️  Uploaded to GCS: {remote_path}")

        # --------------------------------------------------------
        # Delete local file (NEW)
        # --------------------------------------------------------
        try:
            local_path.unlink()
            print(f"🗑️ Deleted local parquet: {local_path}")
        except Exception as e:
            print(f"⚠️ Could not delete parquet: {e}")

    except Exception as e:
        print(f"❌ Error processing {city_name}: {e}")

    finally:
        # --------------------------------------------------------
        # Cleanup temporary raster & folder
        # --------------------------------------------------------
        if clipped_path:
            try:
                Path(clipped_path).unlink()
                print("🧹 Deleted temporary clipped raster.")
            except:
                pass

        if tmp_dir:
            try:
                tmp_dir.rmdir()
            except:
                pass


def main():
    print("🔍 Loading city boundaries…")

    cities = gpd.read_parquet(CITIES_PARQUET).to_crs("EPSG:4326")

    for _, row in cities.iterrows():
        process_city(row)


if __name__ == "__main__":
    main()
