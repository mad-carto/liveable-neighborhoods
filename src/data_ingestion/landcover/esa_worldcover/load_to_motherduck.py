from pathlib import Path
import pandas as pd
import geopandas as gpd
import duckdb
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

    # Drop geometry — DuckDB can't store it as a native column
    df = pd.DataFrame(gdf.drop(columns=["geometry"]))

    print(f"📊 {len(df):,} rows, {len(df.columns)} columns")
    print(f"   columns: {df.columns.tolist()}")

    con = duckdb.connect(CONN_STR)
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

        # Load as-is — stg_esa__h3_landcover.sql will clean this
        con.execute("""
            CREATE OR REPLACE TABLE raw.all_capitals_h3 AS
            SELECT * FROM df
        """)

        count = con.execute("SELECT count(*) FROM raw.all_capitals_h3").fetchone()[0]
        print(f"✅ Loaded {count:,} rows into md:liveable.raw.all_capitals_h3")

        # Preview
        print("\nSample:")
        print(con.execute("SELECT * FROM raw.all_capitals_h3 LIMIT 2").df())

    finally:
        con.close()

if __name__ == "__main__":
    main()