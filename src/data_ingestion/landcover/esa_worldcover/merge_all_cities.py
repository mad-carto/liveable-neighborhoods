from pathlib import Path
import geopandas as gpd
import pandas as pd

# -------------------------------------------------------------------
# Paths
# -------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parents[3]
ESA_DIR = BASE_DIR /  "data" / "raw" / "esa_worldcover" / "year=2021"
OUT_PATH = ESA_DIR / "all_capitals_h3.parquet"

print(f"📂 Reading from: {ESA_DIR}")

# -------------------------------------------------------------------
# Load all city parquet files
# -------------------------------------------------------------------
files = sorted(ESA_DIR.glob("city=*.parquet"))

if not files:
    raise ValueError("No city parquet files found.")

print(f"🔎 Found {len(files)} city files")

gdfs = []
for f in files:
    print(f"  • Loading {f.name}")
    gdf = gpd.read_parquet(f)
    gdfs.append(gdf)

# -------------------------------------------------------------------
# Concatenate
# -------------------------------------------------------------------
gdf_all = gpd.GeoDataFrame(
    pd.concat(gdfs, ignore_index=True),
    geometry="geometry",
    crs="EPSG:4326"
)

print(f"📊 Total rows: {len(gdf_all):,}")

# -------------------------------------------------------------------
# QC: Check duplicates
# -------------------------------------------------------------------
dupes = gdf_all.duplicated(subset=["city", "h3_cell"]).sum()
print(f"⚠️ Duplicate (city, h3_cell) rows: {dupes}")

# -------------------------------------------------------------------
# Compute greenness
# Adjust names if your columns differ
# -------------------------------------------------------------------
green_cols = [c for c in gdf_all.columns if any(x in c for x in ["trees", "grass", "shrub"])]

if not green_cols:
    print("⚠️ No green columns detected automatically.")
else:
    print(f"🌿 Green columns detected: {green_cols}")

    gdf_all["green_m2"] = gdf_all[green_cols].sum(axis=1)

    lc_cols = [c for c in gdf_all.columns if c.endswith("_m2")]
    gdf_all["total_m2"] = gdf_all[lc_cols].sum(axis=1)

    gdf_all["green_fraction"] = gdf_all["green_m2"] / gdf_all["total_m2"]

# -------------------------------------------------------------------
# Save combined GeoParquet
# -------------------------------------------------------------------
gdf_all.to_parquet(OUT_PATH, engine="pyarrow")

print(f"✅ Saved combined GeoParquet to:\n{OUT_PATH}")
print("🚀 Done.")
