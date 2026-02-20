from h3 import h3
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


# -----------------------------------------------------------
# Convert H3 cell → Shapely polygon with correct coord order
# -----------------------------------------------------------

def h3_polygon(h):
    """
    Convert an H3 index into a Shapely Polygon.
    H3 returns coordinates as (lat, lon), but Shapely requires (lon, lat).
    """
    boundary = h3.h3_to_geo_boundary(h, geo_json=True)
    # Swap each (lat, lon) → (lon, lat)
    boundary_lonlat = [(pt[1], pt[0]) for pt in boundary]
    return Polygon(boundary_lonlat)


# -----------------------------------------------------------
# Normalize city geometry → single valid Polygon
# -----------------------------------------------------------

def normalize_polygon(geom):
    """
    Normalize any geometry (Polygon or MultiPolygon) into a valid single
    Polygon for use in h3.polyfill, ensuring:
        - Invalid geometries are fixed
        - Multipolygons merged
        - Holes removed
        - Only exterior ring kept
        - Largest geometry selected if multiple remain
    """

    # Fix self-intersections and invalid shapes
    geom = geom.buffer(0)

    if geom.is_empty:
        raise ValueError("Geometry empty after cleaning with buffer(0).")

    # If already Polygon → keep only the exterior
    if isinstance(geom, Polygon):
        return Polygon(geom.exterior)

    # MultiPolygon → unify
    if isinstance(geom, MultiPolygon):
        merged = unary_union(geom)

        if isinstance(merged, Polygon):
            return Polygon(merged.exterior)

        if isinstance(merged, MultiPolygon):
            # Choose largest polygon by area
            largest = max(merged.geoms, key=lambda g: g.area)
            return Polygon(largest.exterior)

    # Fallback → convex hull
    hull = geom.convex_hull
    return Polygon(hull.exterior)


# -----------------------------------------------------------
# Generate H3 cells for ANY geometry (Polygon or MultiPolygon)
# -----------------------------------------------------------

def generate_h3_cells(geom, res):
    """
    Generate H3 cells for a city boundary of any complexity.
    Ensures valid Polygon GeoJSON passed to h3.polyfill.
    """

    poly = normalize_polygon(geom)

    geojson = {
        "type": "Polygon",
        "coordinates": [list(poly.exterior.coords)]  # MUST be lon/lat!
    }

    return list(h3.polyfill(geojson, res))
