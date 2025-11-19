import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CITIES_PARQUET = BASE_DIR / "data" / "admin_boudaries_european_capitals.parquet"

OVERTURE_LANDCOVER_S3 = (
    "s3://overturemaps-us-west-2/release/2025-10-22.0/"
    "theme=base/type=land_cover/*.parquet"
)

# Target GCS bucket + prefix
GCS_OUTPUT_BUCKET = os.getenv("GCS_OUTPUT_BUCKET")
GCS_OUTPUT_PREFIX = os.getenv("GCS_OUTPUT_PREFIX", "Overture_Maps")

# Local fallback
LOCAL_OUTPUT = BASE_DIR / "output"
LOCAL_OUTPUT.mkdir(exist_ok=True)
