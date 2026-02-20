import geopandas as gpd
from shapely.geometry import Polygon
from esa_worldcover.config import CITIES_PARQUET, H3_RES, LOCAL_OUTPUT
from esa_worldcover.utils.utils_h3 import generate_h3_cells, h3_polygon


def main():
    print("🔍 Loading cities…")
    cities = gpd.read_parquet(CITIES_PARQUET).to_crs("EPSG:4326")

    # Amsterdam is first row (as in your tests)
    city = cities.iloc[0]
    city_name = city["city"] if "city" in city else city["name"]
    geom = city.geometry

    print(f"🏙  Generating H3 cells for {city_name} at res {H3_RES}…")

    h3_ids = generate_h3_cells(geom, H3_RES)
    print(f"Generated {len(h3_ids)} H3 cells")

    # Convert each H3 cell to a polygon
    polys = []
    ids = []

    for h in h3_ids:
        poly = h3_polygon(h)
        polys.append(poly)
        ids.append(h)

    gdf = gpd.GeoDataFrame({"h3_id": ids}, geometry=polys, crs="EPSG:4326")

    out_path = LOCAL_OUTPUT / "test" / "amsterdam_h3_cells.geojson"
    gdf.to_file(out_path, driver="GeoJSON")

    print(f"📁 Saved H3 cells to {out_path}")
    print("Open this file in QGIS to visualize the geometry.")


if __name__ == "__main__":
    main()
