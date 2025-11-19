import geopandas as gpd
from pathlib import Path
import numpy as np
from shapely.ops import transform
import pyproj

from esa_worldcover.config import CITIES_PARQUET, LOCAL_OUTPUT, H3_RES
from esa_worldcover.stac import query_worldcover_items
from esa_worldcover.utils.utils_raster import download_and_clip_worldcover
from esa_worldcover.compute_city import compute_h3_areas_for_city


# --------------------------------------------------------
# TRUE BUFFER DISTANCES (meters)
# --------------------------------------------------------
RASTER_BUFFER_M = 1500   # 1 km buffer for raster clipping
H3_BUFFER_M = 500       # 550 m buffer for H3 polyfill coverage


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


def main():
    print("🔍 Loading cities…")
    cities = gpd.read_parquet(CITIES_PARQUET).to_crs("EPSG:4326")

    # Pick first city
    city = cities.iloc[0]
    city_name = city["city"] if "city" in city else city["name"]
    geom = city.geometry

    print(f"\n🏙 Testing pipeline for: {city_name}")

    test_dir = LOCAL_OUTPUT / "test"
    test_dir.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------
    # BUFFER for raster clipping (TRUE 1500 m)
    # --------------------------------------------------------
    geom_m = transform(project_to_m, geom)
    clipping_geom_m = geom_m.buffer(RASTER_BUFFER_M)
    clipping_geom = transform(project_to_deg, clipping_geom_m)

    # 1. Query WorldCover tiles
    items = query_worldcover_items(clipping_geom, debug=True)
    if not items:
        print("❌ No WorldCover tiles found.")
        return

    # 2. Download + Clip Raster using buffered geometry
    clipped_path = download_and_clip_worldcover(items, clipping_geom, tmp_dir=test_dir)
    print(f"📁 Clipped raster saved to: {clipped_path}")

    # 3. Debug raster pixel values
    import rasterio
    with rasterio.open(clipped_path) as src:
        arr = src.read(1)
        print("Unique raster values (debug):", np.unique(arr))

    # --------------------------------------------------------
    # H3 BUFFER (TRUE 500 m)
    # --------------------------------------------------------
    h3_geom_m = geom_m.buffer(H3_BUFFER_M)
    h3_geom = transform(project_to_deg, h3_geom_m)

    # 4. Compute H3 LC distribution
    df = compute_h3_areas_for_city(
        city_name=city_name,
        raster_path=clipped_path,
        city_geom=h3_geom,
        h3_resolution=H3_RES,
    )

    # 5. Save GeoParquet
    out_path = test_dir / f"{city_name.lower().replace(' ', '_')}.parquet"
    df.to_parquet(out_path, engine="pyarrow")
    print(f"\n📂 Test output saved to: {out_path}")
    print(df.head())

    # 6. Cleanup clipped raster
    try:
        Path(clipped_path).unlink()
        print("🧹 Deleted temporary clipped raster.")
    except:
        pass

    print("\n✔ Test completed successfully.")


if __name__ == "__main__":
    main()
