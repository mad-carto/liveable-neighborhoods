import geopandas as gpd
from pathlib import Path
import numpy as np

from esa_worldcover.config import CITIES_PARQUET, LOCAL_OUTPUT, H3_RES
from esa_worldcover.stac import query_worldcover_items
from esa_worldcover.utils.utils_raster import download_and_clip_worldcover
from esa_worldcover.compute_city import compute_h3_areas_for_city


def main():
    print("🔍 Loading cities…")
    cities = gpd.read_parquet(CITIES_PARQUET).to_crs("EPSG:4326")

    # Pick first city
    city = cities.iloc[0]
    city_name = city["city"] if "city" in city else city["name"]
    geom = city.geometry  # Already normalized!

    print(f"\n🏙 Testing pipeline for: {city_name}")

    test_dir = LOCAL_OUTPUT / "test"
    test_dir.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------
    # BUFFER for raster clipping (300 m → prevents empty border cells)
    # --------------------------------------------------------
    # 0.009 degrees ≈ 1 km buffer
    clipping_geom = geom.buffer(0.009)

    # 1. Query WorldCover tiles
    items = query_worldcover_items(geom, debug=True)
    if not items:
        print("❌ No WorldCover tiles found.")
        return

    # 2. Download + Clip Raster using BUFFERED geometry
    clipped_path = download_and_clip_worldcover(items, clipping_geom, tmp_dir=test_dir)
    print(f"📁 Clipped raster saved to: {clipped_path}")

    # 3. Debug clipped raster values
    import rasterio
    with rasterio.open(clipped_path) as src:
        arr = src.read(1)
        print("Unique raster values (debug):", np.unique(arr))

    # 4. Compute H3 areas using ORIGINAL geometry (no buffer!)
    # Buffer for H3 polygon coverage
    h3_geom = geom.buffer(0.005)  # ~550m
    df = compute_h3_areas_for_city(
        city_name=city_name,
        raster_path=clipped_path,
        city_geom=h3_geom,   # use buffered polyfill geometry
        h3_resolution=H3_RES,
    )


    # 5. Save results as GeoParquet
    out_path = test_dir / f"{city_name.lower().replace(' ', '_')}.parquet"
    df.to_parquet(out_path, engine="pyarrow")
    print(f"\n📂 Test output saved to: {out_path}")
    print(df.head())

    # 6. Cleanup clipped file
    try:
        Path(clipped_path).unlink()
        print("🧹 Deleted temporary clipped raster.")
    except:
        pass

    print("\n✔ Test completed successfully.")


if __name__ == "__main__":
    main()
