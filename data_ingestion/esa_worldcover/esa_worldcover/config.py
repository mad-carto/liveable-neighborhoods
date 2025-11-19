import os
from pathlib import Path

# Base directory (repository root)
BASE_DIR = Path(__file__).resolve().parent.parent

# Cities boundaries input parquet
CITIES_PARQUET = BASE_DIR / "data" / "admin_boudaries_european_capitals.parquet"

# H3 resolution to use throughout the pipeline
H3_RES = 7

# Local output directory
LOCAL_OUTPUT = BASE_DIR / "output"
LOCAL_OUTPUT.mkdir(exist_ok=True, parents=True)

# GCS settings (from environment)
GCS_OUTPUT_BUCKET = os.getenv("GCS_OUTPUT_BUCKET")
GCS_OUTPUT_PREFIX = os.getenv("GCS_OUTPUT_PREFIX", "esa_worldcover")
SERVICE_ACCOUNT_JSON = os.getenv("SERVICE_ACCOUNT_JSON")
