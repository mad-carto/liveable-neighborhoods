"""
Open-Meteo ingestion (LOCAL, resumable, rate-limit aware)

Writes local partitions:
  data/raw/open_meteo/weather_hourly/city=<slug>/<YYYY-MM>.parquet
  data/raw/open_meteo/air_quality_hourly/city=<slug>/<YYYY-MM>.parquet

Reads:
  data/raw/esa_worldcover/year=2021/all_capitals_h3.parquet
(uses h3 centroids as coordinates)

Behavior:
- Idempotent: if partition file exists, skips it
- Handles "Minutely API request limit exceeded" with backoff
- Handles "Hourly API request limit exceeded" by exiting cleanly (for Airflow scheduling)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Iterable, List, Literal

import geopandas as gpd
import pandas as pd
import requests_cache
from retry_requests import retry
import openmeteo_requests


# -----------------------------
# Open-Meteo endpoints
# -----------------------------
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# -----------------------------
# Default date range
# -----------------------------
DEFAULT_START_DATE = "2025-07-01T00:00:00Z"
DEFAULT_END_DATE = "2025-08-01T00:00:00Z"

# -----------------------------
# Variables you want
# -----------------------------
WEATHER_MEASURES = ["temperature_2m", "apparent_temperature", "relative_humidity_2m"]
AIR_MEASURES = ["pm2_5", "nitrogen_dioxide", "ozone"]

# -----------------------------
# Rate-limit handling
# -----------------------------
MAX_RETRIES = 10
MINUTELY_SLEEP_S = 65
# If hourly limit is hit, we exit (Airflow can schedule again later)
EXIT_CODE_HOURLY_LIMIT = 42


Dataset = Literal["weather", "air", "both"]


# -----------------------------------------------------
# Repo paths
# -----------------------------------------------------
def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for p in [start] + list(start.parents):
        if (p / "pyproject.toml").exists():
            return p
    raise RuntimeError("Could not find repo root (pyproject.toml not found).")


REPO_ROOT = find_repo_root(Path(__file__))

ESA_ALL = REPO_ROOT / "data" / "raw" / "esa_worldcover" / "year=2021" / "all_capitals_h3.parquet"

OUT_WEATHER = REPO_ROOT / "data" / "raw" / "open_meteo" / "weather_hourly"
OUT_AIR = REPO_ROOT / "data" / "raw" / "open_meteo" / "air_quality_hourly"
OUT_WEATHER.mkdir(parents=True, exist_ok=True)
OUT_AIR.mkdir(parents=True, exist_ok=True)


def slugify(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in s).strip("_")


# -----------------------------------------------------
# Client
# -----------------------------------------------------
def create_openmeteo_client() -> openmeteo_requests.Client:
    cache_path = REPO_ROOT / ".cache_openmeteo"
    cache_session = requests_cache.CachedSession(str(cache_path), expire_after=-1)
    retry_session = retry(cache_session, retries=5, backoff_factor=0.3)
    return openmeteo_requests.Client(session=retry_session)


# -----------------------------------------------------
# Load H3 centroids
# -----------------------------------------------------
def load_h3_centroids() -> pd.DataFrame:
    if not ESA_ALL.exists():
        raise FileNotFoundError(f"Missing ESA file: {ESA_ALL}")

    gdf = gpd.read_parquet(ESA_ALL)

    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    elif str(gdf.crs) != "EPSG:4326":
        gdf = gdf.to_crs("EPSG:4326")

    cent = gdf.to_crs(3857).centroid.to_crs(4326)

    return pd.DataFrame(
        {
            "city": gdf["city"].astype(str),
            "h3_cell": gdf["h3_cell"].astype(str),
            "lat": cent.y.values,
            "lon": cent.x.values,
        }
    )


# -----------------------------------------------------
# Partition helpers
# -----------------------------------------------------
def month_keys(start_date: str, end_date: str) -> List[str]:
    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)
    return pd.period_range(start=start, end=end, freq="M").astype(str).tolist()


def out_dir_for(dataset: Dataset) -> Path:
    if dataset == "weather":
        return OUT_WEATHER
    if dataset == "air":
        return OUT_AIR
    raise ValueError("dataset must be 'weather' or 'air'")


def partition_path(dataset: Dataset, city_slug: str, year_month: str) -> Path:
    return out_dir_for(dataset) / f"city={city_slug}" / f"{year_month}.parquet"


def partition_exists(dataset: Dataset, city_slug: str, year_month: str) -> bool:
    return partition_path(dataset, city_slug, year_month).exists()


def save_month_partition(dataset: Dataset, city_slug: str, df: pd.DataFrame, year_month: str) -> None:
    city_dir = out_dir_for(dataset) / f"city={city_slug}"
    city_dir.mkdir(parents=True, exist_ok=True)
    out_path = city_dir / f"{year_month}.parquet"
    df.to_parquet(out_path, index=False)
    print(f"✅ saved {out_path} rows={len(df):,}")


# -----------------------------------------------------
# Rate-limit aware request
# -----------------------------------------------------
def request_openmeteo(
    client: openmeteo_requests.Client,
    url: str,
    params: dict,
) -> list:
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return client.weather_api(url, params=params)
        except Exception as e:
            last_err = e
            msg = str(e)

            if "Minutely API request limit exceeded" in msg:
                print(f"⏳ Minutely limit hit. Sleeping {MINUTELY_SLEEP_S}s (attempt {attempt}/{MAX_RETRIES})...")
                time.sleep(MINUTELY_SLEEP_S)
                continue

            if "Hourly API request limit exceeded" in msg:
                print("🕒 Hourly limit hit. Exiting cleanly so scheduler (Airflow) can retry next hour.")
                raise RuntimeError("HOURLY_LIMIT") from e

            # generic transient errors
            print(f"⚠️ Request failed (attempt {attempt}/{MAX_RETRIES}): {e}")
            time.sleep(min(5 * attempt, 30))
            continue

    raise RuntimeError(f"Failed after {MAX_RETRIES} retries. Last error: {last_err}")


# -----------------------------------------------------
# Fetch one dataset for one batch (multi-location)
# -----------------------------------------------------
def fetch_batch(
    client: openmeteo_requests.Client,
    dataset: Dataset,
    city: str,
    batch: pd.DataFrame,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    if dataset == "weather":
        url = WEATHER_URL
        measures = WEATHER_MEASURES
    elif dataset == "air":
        url = AIR_URL
        measures = AIR_MEASURES
    else:
        raise ValueError("fetch_batch dataset must be 'weather' or 'air'")

    lats = ",".join(batch["lat"].map(lambda x: f"{x:.6f}"))
    lons = ",".join(batch["lon"].map(lambda x: f"{x:.6f}"))

    params = {
        "latitude": lats,
        "longitude": lons,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": measures,
        "timezone": "UTC",
    }

    responses = request_openmeteo(client, url, params=params)

    if len(responses) != len(batch):
        raise RuntimeError(f"Response count {len(responses)} != batch size {len(batch)}")

    dfs = []
    for i, resp in enumerate(responses):
        hourly = resp.Hourly()

        time_index = pd.date_range(
            start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
            end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
            freq=pd.Timedelta(seconds=hourly.Interval()),
            inclusive="left",
        )

        out = pd.DataFrame(
            {
                "city": city,
                "h3_cell": batch.iloc[i]["h3_cell"],
                "time_utc": time_index,
            }
        )

        for j, name in enumerate(measures):
            out[name] = hourly.Variables(j).ValuesAsNumpy()

        dfs.append(out)

    return pd.concat(dfs, ignore_index=True)


# -----------------------------------------------------
# Fetch + write per city per month (reduces wasted work)
# -----------------------------------------------------
def ingest_city(
    client: openmeteo_requests.Client,
    city: str,
    city_df: pd.DataFrame,
    dataset: Dataset,
    start_date: str,
    end_date: str,
    batch_size: int,
) -> None:
    city_slug = slugify(city)
    months = month_keys(start_date, end_date)

    for ym in months:
        if partition_exists(dataset, city_slug, ym):
            print(f"⏭️  {dataset} {city} {ym} already exists, skipping")
            continue

        # define month window (inclusive start, inclusive end via Open-Meteo date API)
        month_start = pd.Period(ym).start_time.strftime("%Y-%m-%d")
        month_end = pd.Period(ym).end_time.strftime("%Y-%m-%d")

        # clamp to overall start/end
        ms = max(pd.to_datetime(month_start), pd.to_datetime(start_date)).strftime("%Y-%m-%d")
        me = min(pd.to_datetime(month_end), pd.to_datetime(end_date)).strftime("%Y-%m-%d")

        print(f"📦 Ingesting {dataset} city={city} month={ym} ({ms} → {me})")

        batches = [city_df.iloc[i : i + batch_size] for i in range(0, len(city_df), batch_size)]
        parts = []

        for b_idx, b in enumerate(batches, start=1):
            print(f"  • batch {b_idx}/{len(batches)} (size={len(b)})")
            parts.append(fetch_batch(client, dataset, city, b, ms, me))

        df_city_month = pd.concat(parts, ignore_index=True)
        save_month_partition(dataset, city_slug, df_city_month, ym)


# -----------------------------------------------------
# MAIN
# -----------------------------------------------------
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", choices=["weather", "air", "both"], default="both")
    p.add_argument("--start-date", default=DEFAULT_START_DATE)
    p.add_argument("--end-date", default=DEFAULT_END_DATE)
    p.add_argument("--batch-size", type=int, default=150)
    p.add_argument("--max-cities", type=int, default=0, help="0 = no limit; otherwise process only N cities then exit")
    p.add_argument("--only-city", default="", help="Process a single city name exactly (useful for debugging)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    client = create_openmeteo_client()
    centroids = load_h3_centroids()

    print(f"Loaded {len(centroids):,} H3 centroids from {ESA_ALL}")

    processed = 0
    for city, city_df in centroids.groupby("city"):
        if args.only_city and city != args.only_city:
            continue

        print(f"\n🏙️  City={city} cells={len(city_df)}")

        try:
            if args.dataset in ("weather", "both"):
                ingest_city(
                    client=client,
                    city=city,
                    city_df=city_df,
                    dataset="weather",
                    start_date=args.start_date,
                    end_date=args.end_date,
                    batch_size=args.batch_size,
                )

            if args.dataset in ("air", "both"):
                ingest_city(
                    client=client,
                    city=city,
                    city_df=city_df,
                    dataset="air",
                    start_date=args.start_date,
                    end_date=args.end_date,
                    batch_size=args.batch_size,
                )

        except RuntimeError as e:
            # hourly limit sentinel
            if str(e) == "HOURLY_LIMIT":
                sys.exit(EXIT_CODE_HOURLY_LIMIT)
            raise

        processed += 1
        if args.max_cities and processed >= args.max_cities:
            print(f"\n🛑 Reached --max-cities={args.max_cities}. Exiting cleanly.")
            break

    print("\n🎉 Open-Meteo ingestion finished.")


if __name__ == "__main__":
    main()
