#!/usr/bin/env python3

import geopandas as gpd
from pathlib import Path
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


def normalize_geometry(geom):
    """
    Clean and normalize any geometry:
      - Fix invalid geometries via buffer(0)
      - Merge MultiPolygons
      - Remove holes (exterior only)
      - Pick the largest geometry if multiple remain
      - Ensure final result is a single Polygon
    """
    if geom is None or geom.is_empty:
        return None

    # Fix invalid geometries
    geom = geom.buffer(0)

    if geom.is_empty:
        return None

    # If already Polygon → keep only exterior
    if isinstance(geom, Polygon):
        return Polygon(geom.exterior)

    # MultiPolygon → unify or select largest
    if isinstance(geom, MultiPolygon):

        merged = unary_union(geom)

        # unified to single Polygon
        if isinstance(merged, Polygon):
            return Polygon(merged.exterior)

        # still MultiPolygon → pick largest part
        if isinstance(merged, MultiPolygon):
            largest = max(merged.geoms, key=lambda g: g.area)
            return Polygon(largest.exterior)

    # Fallback: convex hull
    hull = geom.convex_hull
    return Polygon(hull.exterior)


def main():
    BASE_DIR = Path(__file__).resolve().parents[1]
    in_path = BASE_DIR / "data" / "admin_boudaries_european_capitals.parquet"
    out_path = BASE_DIR / "data" / "admin_boundaries_normalized.parquet"

    print(f"📥 Loading: {in_path}")
    gdf = gpd.read_parquet(in_path)

    # Ensure correct CRS
    if gdf.crs is None:
        print("⚠️ Input has no CRS. Assuming EPSG:4326.")
        gdf = gdf.set_crs("EPSG:4326")
    else:
        print(f"ℹ️ Input CRS: {gdf.crs}")

    if gdf.crs != "EPSG:4326":
        print("🔄 Reprojecting to EPSG:4326…")
        gdf = gdf.to_crs("EPSG:4326")

    # Normalize each city boundary
    norm_geoms = []
    for idx, geom in enumerate(gdf.geometry):
        print(f"🛠  Normalizing geometry {idx+1}/{len(gdf)}…")
        try:
            clean = normalize_geometry(geom)
        except Exception as e:
            print(f"  ❌ Failed to normalize geometry: {e}")
            clean = None
        norm_geoms.append(clean)

    gdf["geometry"] = norm_geoms

    # Remove empty geometries
    gdf = gdf[~gdf.geometry.isna()]
    gdf = gdf[gdf.geometry.is_valid]

    print(f"💾 Saving normalized boundaries to: {out_path}")
    gdf.to_parquet(out_path, engine="pyarrow")

    print("✔ Normalization complete!")
    print(f"📊 Saved {len(gdf)} clean city boundaries.")


if __name__ == "__main__":
    main()
