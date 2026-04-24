from pathlib import Path
import pandas as pd
import geopandas as gpd
import duckdb
import h3
import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.environ.get("MOTHERDUCK_TOKEN")
if not TOKEN:
    raise ValueError("MOTHERDUCK_TOKEN not set.")

CONN_STR = f"md:liveable?motherduck_token={TOKEN}"

BASE_DIR = Path(__file__).resolve().parents[4]
PARQUET_PATH = BASE_DIR / "src" / "data" / "raw" / "esa_worldcover" / "year=2021" / "all_capitals_h3.parquet"

def main():
    if not PARQUET_PATH.exists():
        raise FileNotFoundError(f"Missing: {PARQUET_PATH}")

    print(f"📂 Loading {PARQUET_PATH}")
    gdf = gpd.read_parquet(PARQUET_PATH)

    # Extract lat/lon from geometry centroid before dropping it
    gdf["lat"] = gdf.geometry.centroid.y
    gdf["lon"] = gdf.geometry.centroid.x

    # Recompute h3_cell correctly from lat/lon
    # (original parquet has swapped coordinates)
    print("🔄 Recomputing H3 indices from lat/lon...")
    gdf["h3_cell"] = gdf.apply(
        lambda r: h3.latlng_to_cell(r["lat"], r["lon"], 7), axis=1
    )

    # Drop geometry — DuckDB can't store it as a native column
    df = pd.DataFrame(gdf.drop(columns=["geometry"]))

    print(f"📊 {len(df):,} rows, {len(df.columns)} columns")
    print(f"   columns: {df.columns.tolist()}")
    print(f"\nSample h3_cell: {df['h3_cell'].iloc[0]} (should look like 8763a0408ffffff)")

    con = duckdb.connect(CONN_STR)
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

        con.execute("""
            CREATE OR REPLACE TABLE raw.all_capitals_h3 AS
            SELECT * FROM df
        """)

        count = con.execute("SELECT count(*) FROM raw.all_capitals_h3").fetchone()[0]
        print(f"✅ Loaded {count:,} rows into md:liveable.raw.all_capitals_h3")

        # Preview
        print("\nSample:")
        print(con.execute("SELECT city, h3_cell, lat, lon FROM raw.all_capitals_h3 LIMIT 3").df())

    finally:
        con.close()

if __name__ == "__main__":
    main()
