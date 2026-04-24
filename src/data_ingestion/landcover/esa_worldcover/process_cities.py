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
  • saves the results as GeoParquet locally (data/raw/...).

Local-first version (no GCS).
"""

import re
import shutil
from pathlib import Path

import geopandas as gpd
import pyproj
from shapely.ops import transform

from esa_worldcover.config import (
    CITIES_PARQUET,
    H3_RES,
    ESA_OUT_DIR,
    TMP_DIR,
)
from esa_worldcover.stac import query_worldcover_items
from esa_worldcover.utils.utils_raster import download_and_clip_worldcover
from esa_worldcover.compute_city import compute_h3_areas_for_city


# --------------------------------------------------------
# TRUE BUFFER DISTANCES (meters)
# --------------------------------------------------------
RASTER_BUFFER_M = 1500   # 1.5 km buffer for reliable raster clipping
H3_BUFFER_M = 500        # 500 m buffer for H3 coverage area


# --------------------------------------------------------
# Projection transformers (WGS84 <-> ETRS-LAEA Europe)
# --------------------------------------------------------
proj_wgs84 = pyproj.CRS("EPSG:4326")
proj_m = pyproj.CRS("EPSG:3035")

project_to_m = pyproj.Transformer.from_crs(proj_wgs84, proj_m, always_xy=True).transform
project_to_deg = pyproj.Transformer.from_crs(proj_m, proj_wgs84, always_xy=True).transform


def slugify(text: str) -> str:
    """Safe slug for filenames/paths."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def process_city(row):
    city_name = row["city"] if "city" in row else row.get("name", "unknown")
    geom = row.geometry

    print(f"\n🏙  Processing: {city_name}")

    clipped_path = None
    tmp_dir = None

    city_slug = slugify(city_name)

    try:
        # --------------------------------------------------------
        # Query tiles
        # --------------------------------------------------------
        items = query_worldcover_items(geom)
        if not items:
            print(f"❌ No WorldCover tiles for {city_name}")
            return

        # Temporary directory for this city's raster
        tmp_dir = TMP_DIR / city_slug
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
        # TRUE meter-based buffer for H3 coverage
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
        # Save local GeoParquet (raw)
        # --------------------------------------------------------
        out_path = ESA_OUT_DIR / f"city={city_slug}.parquet"
        df.to_parquet(out_path, engine="pyarrow")
        print(f"📁 Saved locally: {out_path}")

    except Exception as e:
        print(f"❌ Error processing {city_name}: {e}")

    finally:
        # Cleanup temporary clipped raster
        if clipped_path:
            try:
                Path(clipped_path).unlink()
                print("🧹 Deleted temporary clipped raster.")
            except Exception:
                pass

        # Cleanup temporary folder (may contain downloaded tiles)
        if tmp_dir and tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    print("🔍 Loading city boundaries…")
    cities = gpd.read_parquet(CITIES_PARQUET)

    # Ensure CRS
    if cities.crs is None:
        print("⚠️ No CRS found on boundaries. Assuming EPSG:4326.")
        cities = cities.set_crs("EPSG:4326")
    elif str(cities.crs) != "EPSG:4326":
        cities = cities.to_crs("EPSG:4326")

    for _, row in cities.iterrows():
        process_city(row)


if __name__ == "__main__":
    main()
