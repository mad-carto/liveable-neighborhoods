from pathlib import Path

# -------------------------------------------------------------------
# Repo root (data_ingestion/esa_worldcover/esa_worldcover/config.py)
# parents[3] -> repo root
# -------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[3]

# -------------------------------------------------------------------
# Inputs
# -------------------------------------------------------------------
# NOTE: update filename if yours differs (typo "boudaries" is common)
CITIES_PARQUET = REPO_ROOT / "data" / "raw" / "admin_boudaries_european_capitals.parquet"

# -------------------------------------------------------------------
# Parameters
# -------------------------------------------------------------------
H3_RES = 7
WORLD_COVER_YEAR = 2021

# -------------------------------------------------------------------
# Local outputs (raw)
# -------------------------------------------------------------------
ESA_OUT_DIR = REPO_ROOT / "data" / "raw" / "esa_worldcover" / f"year={WORLD_COVER_YEAR}"
ESA_OUT_DIR.mkdir(parents=True, exist_ok=True)

# -------------------------------------------------------------------
# Local temp workspace (interim)
# -------------------------------------------------------------------
TMP_DIR = REPO_ROOT / "data" / "interim" / "esa_worldcover_tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)
