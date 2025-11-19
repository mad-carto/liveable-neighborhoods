import geopandas as gpd
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


def _report(name, success, message=""):
    status = "✔️ PASS" if success else "❌ FAIL"
    print(f"  - {status} | {name} {message}")
    return {"check": name, "success": success, "message": message}

# ------------------------
# Individual validations
# ------------------------

def validate_non_empty(gdf, city):
    if gdf is None or len(gdf) == 0:
        return _report("Non-empty GeoDataFrame", False, f"({city}) - 0 rows.")
    return _report("Non-empty GeoDataFrame", True, f"({len(gdf)} rows)")


def validate_crs(gdf):
    if gdf.crs is None:
        return _report("CRS present", False, "Missing CRS")
    if gdf.crs.to_string() != "EPSG:4326":
        return _report("CRS EPSG:4326", False, f"Found {gdf.crs}")
    return _report("CRS EPSG:4326", True)


def validate_required_columns(gdf):
    required = ["geometry", "subtype", "theme", "type"]
    missing = [c for c in required if c not in gdf.columns]
    if missing:
        return _report("Required columns", False, f"Missing: {missing}")
    return _report("Required columns", True)


def validate_geometry_types(gdf):
    valid_types = (Polygon, MultiPolygon)
    invalid = gdf[~gdf.geometry.apply(lambda g: isinstance(g, valid_types))]
    if not invalid.empty:
        return _report("Geometry type check", False, f"{len(invalid)} invalid types")
    return _report("Geometry type check", True)


def validate_geometry_validity(gdf):
    invalid = gdf[~gdf.geometry.is_valid]
    if len(invalid) > 0:
        gdf.loc[~gdf.geometry.is_valid, "geometry"] = (
            gdf.loc[~gdf.geometry.is_valid, "geometry"].buffer(0)
        )
        return _report("Geometry validity", True, f"Repaired {len(invalid)} invalid geometries")
    return _report("Geometry validity", True)


def validate_bbox_sanity(gdf, city):
    xmin, ymin, xmax, ymax = gdf.total_bounds
    if not (-180 <= xmin <= 180 and -180 <= xmax <= 180):
        return _report("BBox sanity (lon)", False, f"Out of range for {city}")
    if not (-90 <= ymin <= 90 and -90 <= ymax <= 90):
        return _report("BBox sanity (lat)", False, f"Out of range for {city}")
    return _report("BBox sanity", True)


def validate_city_coverage(gdf, city_geom, city):
    if gdf.geometry.intersects(city_geom).sum() == 0:
        return _report("City coverage", False, f"No polygons intersect city.")
    return _report("City coverage", True)



# ------------------------
# MASTER VALIDATOR
# ------------------------

def run_all_validations(gdf, city_geom, city):
    print(f"\n🔍 Running validation for {city}…")

    checks = [
        validate_non_empty(gdf, city),
        validate_crs(gdf),
        validate_required_columns(gdf),
        validate_geometry_types(gdf),
        validate_bbox_sanity(gdf, city),
        validate_city_coverage(gdf, city_geom, city),
    ]

    if all(c["success"] for c in checks):
        print(f"✅ Validation PASSED for {city}\n")
        return True
    else:
        print(f"❌ Validation FAILED for {city}\n")
        for c in checks:
            if not c["success"]:
                print(f"  → Failed: {c['check']} ({c['message']})")
        raise ValueError(f"Validation failed for {city}")
