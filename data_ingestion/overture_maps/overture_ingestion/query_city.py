import geopandas as gpd
from shapely import wkt
from overture_ingestion.config import OVERTURE_LANDCOVER_S3
from overture_ingestion.data_quality_check_parquet import run_all_validations


def query_land_cover_for_city(con, city, geom):
    """
    Extract Overture land cover polygons that intersect a given city,
    convert to a GeoDataFrame, clip precisely to city borders,
    run validation, and return the final cleaned GeoDataFrame.
    """

    # --- 1. City bounding box (NO padding) ---
    minx, miny, maxx, maxy = geom.bounds

    city_wkt = geom.wkt

    # --- 2. Query Overture S3 with BBOX filter and spatial intersection ---
    query = f"""
        WITH raw AS (
            SELECT *
            FROM read_parquet('{OVERTURE_LANDCOVER_S3}', filename=true, hive_partitioning=1)
            WHERE
                bbox.xmin < {maxx}
                AND bbox.xmax > {minx}
                AND bbox.ymin < {maxy}
                AND bbox.ymax > {miny}
        )
        SELECT
            id,
            ST_AsText(raw.geometry) AS wkt_geometry,
            raw.theme,
            raw.type,
            raw.subtype,
            raw.cartography,
            raw.sources
        FROM raw
        WHERE ST_Intersects(
            raw.geometry,
            ST_GeomFromText('{city_wkt}')
        );
    """

    df = con.query(query).to_df()

    print("DEBUG → Extracted candidate polygons:", len(df))

    # --- 3. Convert WKT → shapely ---
    df["geometry"] = df["wkt_geometry"].apply(wkt.loads)
    df = df.drop(columns=["wkt_geometry"])

    gdf = gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")

    # --- 4. Clip precisely to city boundary ---
    city_gdf = gpd.GeoDataFrame({"geometry": [geom]}, crs="EPSG:4326")
    gdf = gpd.overlay(gdf, city_gdf, how="intersection", keep_geom_type=True)

    print(f"DEBUG → After clipping to {city}: {len(gdf)} polygons remain")

    # --- 5. Add city name as *first* column ---
    gdf.insert(0, "city", city)

    # --- 6. Validation ---
    run_all_validations(gdf, geom, city)

    return gdf
