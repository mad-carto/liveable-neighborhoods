"""
src/data_ingestion/open_meteo.py
=================================
Open-Meteo daily ingestion → MotherDuck

Fetches yesterday's hourly weather + air quality for every H3 cell
centroid across all 42 cities.

Run daily via GitHub Actions — accumulates historical data over time.

Writes to:
  raw.openmeteo_weather       (temperature, apparent_temperature, humidity)
  raw.openmeteo_air_quality   (pm2_5, nitrogen_dioxide, ozone)

Behaviour
---------
- Fetches yesterday's data only (date.today() - 1 day)
- Idempotent: skips city+dataset if yesterday already loaded
- Handles minutely rate limit with 65s sleep
- Handles hourly rate limit by exiting with code 42
- 1s sleep between batches to respect 1 req/s limit

Run
---
  poetry run python src/data_ingestion/open_meteo.py
  poetry run python src/data_ingestion/open_meteo.py --only-city Berlin
  poetry run python src/data_ingestion/open_meteo.py --dataset weather
  poetry run python src/data_ingestion/open_meteo.py --date 2025-07-01
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import geopandas as gpd
import pandas as pd
import requests_cache
from retry_requests import retry
import openmeteo_requests

from data_ingestion.db.connection import get_conn

# ── endpoints ──────────────────────────────────────────────────────────────────
# forecast API includes past 3 months — perfect for daily ingestion
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL     = "https://air-quality-api.open-meteo.com/v1/air-quality"

# ── variables ──────────────────────────────────────────────────────────────────
WEATHER_VARS = ["temperature_2m", "apparent_temperature", "relative_humidity_2m"]
AIR_VARS     = ["pm2_5", "nitrogen_dioxide", "ozone"]

# ── rate limit ─────────────────────────────────────────────────────────────────
MAX_RETRIES      = 10
MINUTELY_SLEEP_S = 65
EXIT_CODE_HOURLY = 42
BATCH_SIZE       = 150
BATCH_SLEEP_S    = 1.0

Dataset = Literal["weather", "air", "both"]

# ── paths ──────────────────────────────────────────────────────────────────────
def _find_repo_root(start: Path) -> Path:
    for p in [start.resolve(), *start.resolve().parents]:
        if (p / "pyproject.toml").exists():
            return p
    raise RuntimeError("Repo root not found.")

REPO_ROOT = _find_repo_root(Path(__file__))
ESA_ALL   = REPO_ROOT / "src" / "data" / "raw" / "esa_worldcover" / "year=2021" / "all_capitals_h3.parquet"


def slugify(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in s).strip("_")


# ── H3 centroids ───────────────────────────────────────────────────────────────
def load_h3_centroids() -> pd.DataFrame:
    if not ESA_ALL.exists():
        raise FileNotFoundError(f"Missing ESA file: {ESA_ALL}")

    gdf = gpd.read_parquet(ESA_ALL)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    elif str(gdf.crs) != "EPSG:4326":
        gdf = gdf.to_crs("EPSG:4326")

    cent = gdf.to_crs(3857).centroid.to_crs(4326)
    return pd.DataFrame({
        "city":    gdf["city"].astype(str).values,
        "h3_cell": gdf["h3_cell"].astype(str).values,
        "lat":     cent.y.values,
        "lon":     cent.x.values,
    })


# ── idempotency ────────────────────────────────────────────────────────────────
def already_loaded(con, city: str, dataset: Dataset, date_str: str) -> bool:
    """
    Returns True if yesterday's data is already in MotherDuck for
    this city + dataset combination.
    """
    table = (
        "raw.openmeteo_weather"
        if dataset == "weather"
        else "raw.openmeteo_air_quality"
    )
    count = con.execute(f"""
        SELECT count(*)
        FROM {table}
        WHERE city    = ?
          AND time_utc::DATE = ?::DATE
    """, [city, date_str]).fetchone()[0]
    return count > 0


# ── Open-Meteo client ──────────────────────────────────────────────────────────
def create_client() -> openmeteo_requests.Client:
    cache_path    = REPO_ROOT / ".cache_openmeteo"
    cache_session = requests_cache.CachedSession(str(cache_path), expire_after=3600)
    retry_session = retry(cache_session, retries=5, backoff_factor=0.3)
    return openmeteo_requests.Client(session=retry_session)


# ── rate-limit aware API call ──────────────────────────────────────────────────
def call_api(client: openmeteo_requests.Client, url: str, params: dict) -> list:
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return client.weather_api(url, params=params)
        except Exception as e:
            last_err = e
            msg      = str(e)

            if "Minutely API request limit exceeded" in msg:
                print(f"⏳ Minutely limit. Sleeping {MINUTELY_SLEEP_S}s "
                      f"(attempt {attempt}/{MAX_RETRIES})")
                time.sleep(MINUTELY_SLEEP_S)
                continue

            if "Hourly API request limit exceeded" in msg:
                raise RuntimeError("HOURLY_LIMIT") from e

            print(f"⚠️  Request failed attempt {attempt}/{MAX_RETRIES}: {e}")
            time.sleep(min(5 * attempt, 30))

    raise RuntimeError(f"Failed after {MAX_RETRIES} retries. Last: {last_err}")


# ── fetch one batch ────────────────────────────────────────────────────────────
def fetch_batch(
    client:   openmeteo_requests.Client,
    dataset:  Dataset,
    city:     str,
    batch:    pd.DataFrame,
    date_str: str,
) -> pd.DataFrame:
    """
    Fetches weather or air quality for a batch of H3 cells for one day.
    Returns a DataFrame ready to INSERT into MotherDuck.
    """
    url      = WEATHER_URL if dataset == "weather" else AIR_URL
    measures = WEATHER_VARS if dataset == "weather" else AIR_VARS

    params = {
        "latitude":   [round(r.lat, 6) for r in batch.itertuples()],
        "longitude":  [round(r.lon, 6) for r in batch.itertuples()],
        "start_date": date_str,
        "end_date":   date_str,
        "hourly":     measures,
        "timezone":   "UTC"   
        }

    responses = call_api(client, url, params)

    if len(responses) != len(batch):
        raise RuntimeError(
            f"Response count {len(responses)} != batch size {len(batch)}"
        )

    dfs        = []
    batch_list = batch.reset_index(drop=True)

    for i, resp in enumerate(responses):
        hourly = resp.Hourly()

        time_index = pd.date_range(
            start=pd.to_datetime(hourly.Time(),    unit="s", utc=True),
            end=  pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
            freq= pd.Timedelta(seconds=hourly.Interval()),
            inclusive="left",
        )

        df = pd.DataFrame({
            "city":     city,
            "h3_cell":  batch_list.iloc[i]["h3_cell"],
            "time_utc": time_index,
        })

        for j, name in enumerate(measures):
            df[name] = hourly.Variables(j).ValuesAsNumpy()

        # keep only the target date
        df = df[df["time_utc"].dt.date == pd.to_datetime(date_str).date()]
        dfs.append(df)

    return pd.concat(dfs, ignore_index=True)


# ── write to MotherDuck ────────────────────────────────────────────────────────
def insert_weather(con, df: pd.DataFrame) -> int:
    con.execute("""
        INSERT OR IGNORE INTO raw.openmeteo_weather
            (city, h3_cell, time_utc,
             temperature_2m, apparent_temperature, relative_humidity_2m)
        SELECT city, h3_cell, time_utc,
               temperature_2m, apparent_temperature, relative_humidity_2m
        FROM df
        WHERE temperature_2m     IS NOT NULL
           OR apparent_temperature IS NOT NULL
           OR relative_humidity_2m IS NOT NULL
    """)
    return len(df)


def insert_air_quality(con, df: pd.DataFrame) -> int:
    con.execute("""
        INSERT OR IGNORE INTO raw.openmeteo_air_quality
            (city, h3_cell, time_utc,
             pm2_5, nitrogen_dioxide, ozone)
        SELECT city, h3_cell, time_utc,
               pm2_5, nitrogen_dioxide, ozone
        FROM df
        WHERE pm2_5            IS NOT NULL
           OR nitrogen_dioxide IS NOT NULL
           OR ozone            IS NOT NULL
    """)
    return len(df)


# ── ingest one city ────────────────────────────────────────────────────────────
def ingest_city(
    client:   openmeteo_requests.Client,
    con,
    city:     str,
    city_df:  pd.DataFrame,
    dataset:  Dataset,
    date_str: str,
) -> None:
    if already_loaded(con, city, dataset, date_str):
        print(f"⏭️  {dataset} {city} {date_str} already loaded — skipping")
        return

    n_cells   = len(city_df)
    n_batches = (n_cells + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"📦 {dataset} {city} {date_str}: {n_cells} cells → {n_batches} batches")

    total_rows = 0
    for b_idx in range(n_batches):
        batch = city_df.iloc[b_idx * BATCH_SIZE : (b_idx + 1) * BATCH_SIZE]
        df    = fetch_batch(client, dataset, city, batch, date_str)

        if dataset == "weather":
            total_rows += insert_weather(con, df)
        else:
            total_rows += insert_air_quality(con, df)

        if b_idx < n_batches - 1:
            time.sleep(BATCH_SLEEP_S)

    print(f"✅ {dataset} {city} {date_str} → {total_rows:,} rows")


# ── CLI ────────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
    p = argparse.ArgumentParser(
        description="Ingest Open-Meteo daily data into MotherDuck."
    )
    p.add_argument("--dataset",    choices=["weather", "air", "both"], default="both")
    p.add_argument("--only-city",  default="",
                   help="Process one city only (useful for testing)")
    p.add_argument("--max-cities", type=int, default=0)
    p.add_argument("--date",       default=yesterday,
                   help=f"Date to fetch (YYYY-MM-DD). Defaults to yesterday ({yesterday})")
    return p.parse_args()


# ── main ───────────────────────────────────────────────────────────────────────
def main() -> None:
    args      = parse_args()
    client    = create_client()
    centroids = load_h3_centroids()
    date_str  = args.date

    print(f"📅 Fetching date: {date_str}")
    print(f"📍 {len(centroids):,} H3 centroids across "
          f"{centroids['city'].nunique()} cities")

    processed = 0

    with get_conn() as con:
        for city, city_df in centroids.groupby("city"):
            if args.only_city and city != args.only_city:
                continue

            print(f"\n🏙️  City={city}  cells={len(city_df)}")

            try:
                if args.dataset in ("weather", "both"):
                    ingest_city(client, con, city, city_df, "weather", date_str)

                if args.dataset in ("air", "both"):
                    ingest_city(client, con, city, city_df, "air", date_str)

            except RuntimeError as e:
                if str(e) == "HOURLY_LIMIT":
                    print("🕒 Hourly limit hit — sleeping 60 minutes then resuming...")
                    time.sleep(3600)
                    # retry the same city
                    try:
                        if args.dataset in ("weather", "both"):
                            ingest_city(client, con, city, city_df, "weather", date_str)
                        if args.dataset in ("air", "both"):
                            ingest_city(client, con, city, city_df, "air", date_str)
                    except RuntimeError as e2:
                        if str(e2) == "HOURLY_LIMIT":
                            print("🕒 Hourly limit hit again — exiting cleanly.")
                            sys.exit(EXIT_CODE_HOURLY)
                        raise
                else:
                    raise

            processed += 1
            if args.max_cities and processed >= args.max_cities:
                print(f"\n🛑 Reached --max-cities={args.max_cities}. Done.")
                break

    print("\n🎉 Open-Meteo ingestion complete.")


if __name__ == "__main__":
    main()