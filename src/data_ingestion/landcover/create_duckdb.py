from pathlib import Path
import duckdb

# ---------------------------------------------------
# Resolve repo root dynamically
# Adjust parents[] if needed depending on location
# ---------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[3]

DB_PATH = REPO_ROOT / "data" / "interim" / "liveable.duckdb"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

print(f"Creating database at: {DB_PATH}")

con = duckdb.connect(str(DB_PATH))

# Example: load ESA parquet
ESA_PATH = REPO_ROOT / "data" / "raw" / "esa_worldcover" / "year=2021" / "all_capitals_h3.parquet"

con.execute(f"""
CREATE OR REPLACE TABLE h3_landcover AS
SELECT * FROM read_parquet('{ESA_PATH}')
""")

print("✅ Table created.")
print(con.sql("SELECT COUNT(*) FROM h3_landcover").fetchall())
