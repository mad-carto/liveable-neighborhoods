import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import rasterio.features

from esa_worldcover.utils.utils_h3 import generate_h3_cells, h3_polygon
from esa_worldcover.labels import ESA_CLASS_HUMAN

PIXEL_AREA_M2 = 100  # 10m x 10m pixels


def compute_h3_areas_for_city(city_name, raster_path, city_geom, h3_resolution):
    """
    Compute area per land-cover class per H3 cell.
    Return a *wide-format* GeoDataFrame:
        one row per H3 cell, one column per LC class.
    """

    # ----------------------------
    # Load clipped raster
    # ----------------------------
    with rasterio.open(raster_path) as src:
        raster = src.read(1)
        transform = src.transform

    uniq = np.unique(raster)
    print("Raster unique values:", uniq)

    # ----------------------------
    # Generate H3 cells
    # ----------------------------
    h3_cells = generate_h3_cells(city_geom, h3_resolution)
    print(f"Generated {len(h3_cells)} H3 cells")

    rows = []

    # ----------------------------
    # Loop through H3 cells
    # ----------------------------
    for h in h3_cells:
        hex_poly = h3_polygon(h)

        mask = rasterio.features.geometry_mask(
            [hex_poly],
            transform=transform,
            invert=True,
            out_shape=raster.shape
        )

        pixels = raster[mask]
        if pixels.size == 0:
            continue

        unique, counts = np.unique(pixels, return_counts=True)

        for cls, cnt in zip(unique, counts):
            area = cnt * PIXEL_AREA_M2

            rows.append({
                "city": city_name,
                "h3_cell": h,
                "geometry": hex_poly,
                "lc_class": int(cls),
                "area_m2": float(area)
            })

    if len(rows) == 0:
        return gpd.GeoDataFrame(columns=["city", "h3_cell", "geometry"], geometry="geometry", crs="EPSG:4326")

    df_long = pd.DataFrame(rows)

    # --------------------------------------------------
    # PIVOT: one row per H3 cell, columns = lc_class_m2
    # --------------------------------------------------
    df_wide = df_long.pivot_table(
        index=["city", "h3_cell"],
        columns="lc_class",
        values="area_m2",
        aggfunc="sum",
        fill_value=0
    ).reset_index()

    # Add human-readable column names like "trees_m2"
    rename_dict = {cls: ESA_CLASS_HUMAN.get(cls, f"class_{cls}") + "_m2"
                   for cls in df_wide.columns if isinstance(cls, int)}

    df_wide.rename(columns=rename_dict, inplace=True)

    # Attach geometry back
    df_geoms = df_long.groupby("h3_cell").first()[["geometry"]]
    df_final = df_wide.merge(df_geoms, on="h3_cell")

    # Make GeoDataFrame
    gdf = gpd.GeoDataFrame(df_final, geometry="geometry", crs="EPSG:4326")

    return gdf
