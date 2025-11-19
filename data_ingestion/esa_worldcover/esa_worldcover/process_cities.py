"""
Process WorldCover data for a set of cities and compute land-cover
statistics aggregated to H3 hexagons.

This script:
  • loads city boundaries,
  • applies true meter-based buffers (1.5 km for raster clipping,
    500 m for H3 coverage) using ETRS-LAEA (EPSG:3035),
  • queries ESA WorldCover tiles overlapping each buffered geometry,
  • downloads and clips rasters to the per-city extent,
  • computes land-cover area statistics for each H3 cell,
  • saves the results as GeoParquet, and
  • uploads each output file to a bucket on Google Cloud Storage.

The buffering ensures:
  • complete WorldCover tile coverage around city boundaries,
  • no missing pixels at edges, and
  • consistent physical distances across all European latitudes.

This script is intended as the production version of the processing
pipeline used to generate harmonized land-cover metrics for all cities
in the dataset.
"""

import geopandas as gpd
from pathlib import Path
from shapely.ops import transform
import pyproj

from esa_worldcover.config import (
    CITIES_PARQUET,
    LOCAL_OUTPUT,
    H3_RES,
    GCS_OUTPUT_PREFIX
)
from esa_worldcover.stac import query_worldcover_items
    # rest of imports
from esa_worldcover.utils.utils_raster import download_and_clip_worldcover
from esa_worldcover.compute_city import compute_h3_areas_for_city
from esa_worldcover.utils.utils_gcs import upload_file


# --------------------------------------------------------
# TRUE BUFFER DISTANCES (meters)
# --------------------------------------------------------
RASTER_BUFFER_M = 1500   # 1.5 km buffer for reliable raster clipping
H3_BUFFER_M = 500        # 500 m buffer for H3 polyfill area


# --------------------------------------------------------
# Projection transformers (WGS84 <-> ETRS-LAEA Europe)
# --------------------------------------------------------
proj_wgs84 = pyproj.CRS("EPSG:4326")
proj_m = pyproj.CRS("EPSG:3035")

project_to_m = pyproj.Transformer.from_crs(
    proj_wgs84, proj_m, always_xy=True
).transform
project_to_deg = pyproj.Transformer.from_crs(
    proj_m, proj_wgs84, always_xy=True
).transform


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

        # Temporary directory for this city's raster
        tmp_dir = LOCAL_OUTPUT / "tmp" / city_name
        tmp_dir.mkdir(parents=True, exist_ok=True)

        # --------------------------------------------------------
        # TRUE meter-based buffer for raster clipping
        # --------------------------------------------------------
        geom_m = transform(project_to_m, geom)
        clipping_geom_m = geom_m.buffer(RASTER_BUFFER_M)
        clipping_geom = transform(project_to_deg, clipping_geom_m)

        # Clip raster
        clipped_path = download_and_clip_worldcover(items, clipping_geom, tmp_dir)

        # --------------------------------------------------------
        # TRUE meter-based buffer for H3
        # --------------------------------------------------------
        h3_geom_m = geom_m.buffer(H3_BUFFER_M)
        h3_geom = transform(project_to_deg, h3_geom_m)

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
        # Delete local file
        # --------------------------------------------------------
        try:
            local_path.unlink()
            print(f"🗑️ Deleted local parquet: {local_path}")
        except Exception as e:
            print(f"⚠️ Could not delete parquet: {e}")

    except Exception as e:
        print(f"❌ Error processing {city_name}: {e}")

    finally:
        # Cleanup temporary raster & folder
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
