"""
src/data_ingestion/open_aq_bbox.py
====================================
OpenAQ daily ingestion → MotherDuck

Fetches yesterday's measurements for all 42 cities covering all 5 EAQI pollutants:
pm25, pm10, no2, o3, so2

Strategy
--------
- Uses admin boundary polygons to derive one buffered bounding box per city.
- Sensor discovery is checkpointed — only runs once, saved to raw.openaq_sensors.
  Only sensors active within last 7 days kept.
- Fetches yesterday's data only — active sensors have max 24 rows,
  no pagination needed.
- Writes directly to raw.openaq_measurements.
- Idempotent — INSERT OR IGNORE skips already loaded rows.
- If a day is missed, rerun with --date YYYY-MM-DD to backfill.

Tables (run once in MotherDuck):

    CREATE TABLE raw.openaq_sensors (
        sensor_id     INTEGER PRIMARY KEY,
        location_id   INTEGER,
        city          VARCHAR,
        parameter     VARCHAR,
        lat           DOUBLE,
        lon           DOUBLE,
        locality      VARCHAR,
        last_reported VARCHAR
    );

    CREATE TABLE raw.openaq_measurements (
        sensor_id   INTEGER,
        time_utc    TIMESTAMPTZ,
        city        VARCHAR,
        location_id INTEGER,
        parameter   VARCHAR,
        value       DOUBLE,
        lat         DOUBLE,
        lon         DOUBLE,
        locality    VARCHAR,
        PRIMARY KEY (sensor_id, time_utc)
    );

Run
---
  poetry run python src/data_ingestion/open_aq_bbox.py
  poetry run python src/data_ingestion/open_aq_bbox.py --only-city Berlin
  poetry run python src/data_ingestion/open_aq_bbox.py --date 2025-07-15
  poetry run python src/data_ingestion/open_aq_bbox.py --reset-sensors
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import geopandas as gpd
import pandas as pd
import requests
from dotenv import load_dotenv

from data_ingestion.db.connection import get_conn, init_schema

load_dotenv()

# ── config ─────────────────────────────────────────────────────────────────────
API_KEY = os.getenv("OPENAQ_API_KEY")
if not API_KEY:
    raise ValueError("OPENAQ_API_KEY not set in environment or .env")

BASE_URL          = "https://api.openaq.org/v3"
LOCATIONS_URL     = f"{BASE_URL}/locations"
SENSOR_HOURLY_URL = f"{BASE_URL}/sensors/{{sensor_id}}/measurements/hourly"

# All 5 EAQI pollutants
TARGET_PARAMS   = frozenset({"pm25", "pm10", "no2", "o3", "so2"})
PAGE_SIZE       = 100
MAX_RETRIES     = 5
REQUEST_SLEEP_S = 0.5

# sensors must have reported within this many days to be considered active
ACTIVE_WITHIN_DAYS = 7

# ── paths ──────────────────────────────────────────────────────────────────────
def _find_repo_root(start: Path) -> Path:
    for p in [start.resolve(), *start.resolve().parents]:
        if (p / "pyproject.toml").exists():
            return p
    raise RuntimeError("Repo root not found.")

REPO_ROOT = _find_repo_root(Path(__file__))
ADMIN_BOUNDARIES = REPO_ROOT / "src" / "data" / "raw" / "admin_boudaries_european_capitals.parquet"


# ── helpers ────────────────────────────────────────────────────────────────────
def load_city_geoms(buffer_m: int = 3_000) -> gpd.GeoDataFrame:
    if not ADMIN_BOUNDARIES.exists():
        raise FileNotFoundError(f"Missing admin boundaries file: {ADMIN_BOUNDARIES}")
    gdf = gpd.read_parquet(ADMIN_BOUNDARIES)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    elif str(gdf.crs) != "EPSG:4326":
        gdf = gdf.to_crs("EPSG:4326")
    cities = gdf[["city", "geometry"]].copy()
    cities["geometry"] = cities.geometry.buffer(0)
    cities = cities.dissolve(by="city").reset_index()
    cities_m = cities.to_crs(3857)
    cities_m["geometry"] = cities_m.geometry.buffer(buffer_m)
    return cities_m.to_crs(4326)


def bbox_str(geom) -> str:
    minx, miny, maxx, maxy = geom.bounds
    return f"{minx},{miny},{maxx},{maxy}"


# ── HTTP ───────────────────────────────────────────────────────────────────────
def _rate_limit_sleep(resp: requests.Response) -> None:
    try:
        remaining = int(resp.headers.get("x-ratelimit-remaining", 999))
        reset_s   = int(resp.headers.get("x-ratelimit-reset", 0))
    except ValueError:
        return
    if remaining <= 2 and reset_s:
        print(f"⏳ Rate limit low ({remaining} remaining). Sleeping {reset_s}s.")
        time.sleep(reset_s + 1)


def api_get(
    session: requests.Session,
    url:     str,
    params:  Dict,
) -> Tuple[Optional[Dict], bool]:
    headers = {"X-API-Key": API_KEY}
    backoff = 3

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, headers=headers, params=params, timeout=15)
        except requests.exceptions.Timeout:
            print(f"⏳ Timeout attempt {attempt}/{MAX_RETRIES}. Sleeping {backoff}s.")
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue

        if resp.status_code == 408:
            return None, True

        if resp.status_code == 429:
            try:
                reset_s = int(resp.headers.get("x-ratelimit-reset", backoff))
            except ValueError:
                reset_s = backoff
            print(f"⏳ 429 rate limit. Sleeping {reset_s}s.")
            time.sleep(reset_s + 1)
            continue

        if resp.status_code in (500, 502, 503, 504):
            print(f"⏳ HTTP {resp.status_code} attempt {attempt}/{MAX_RETRIES}. "
                  f"Sleeping {backoff}s.")
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue

        resp.raise_for_status()
        _rate_limit_sleep(resp)
        data = resp.json()
        return (data if isinstance(data, dict) else {}), False

    print(f"⚠️  Giving up on {url} after {MAX_RETRIES} retries.")
    return None, False


# ── parameter normalisation ────────────────────────────────────────────────────
def normalize_param(param: Dict) -> Optional[str]:
    name = (param.get("name") or "").lower().replace("_", "").replace(".", "")
    disp = (param.get("displayName") or "").lower().replace(" ", "")
    if "pm25" in name or "pm2.5" in disp or ("pm2" in disp and "5" in disp):
        return "pm25"
    if "pm10" in name or "pm10" in disp:
        return "pm10"
    if "no2" in name or "no₂" in disp:
        return "no2"
    if name == "o3" or "o₃" in disp or "ozone" in name:
        return "o3"
    if "so2" in name or "so₂" in disp or "sulphur" in name or "sulfur" in name:
        return "so2"
    return None


# ── sensor discovery ───────────────────────────────────────────────────────────
def sensors_already_discovered(con) -> bool:
    return con.execute(
        "SELECT count(*) FROM raw.openaq_sensors"
    ).fetchone()[0] > 0


def reset_sensors(con) -> None:
    con.execute("DELETE FROM raw.openaq_sensors")
    print("🗑️  Cleared sensors — will re-discover on next run.")


def discover_and_save_sensors(
    session:    requests.Session,
    con,
    cities_gdf: gpd.GeoDataFrame,
    only_city:  str = "",
) -> List[Dict]:
    print("🔍 Discovering active sensors (first run only)...")
    cutoff      = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=ACTIVE_WITHIN_DAYS)
    all_sensors = []

    for row in cities_gdf.itertuples(index=False):
        city = row.city
        if only_city and city != only_city:
            continue

        locations, _ = _paginated_get_locations(session, bbox_str(row.geometry))

        if not locations:
            print(f"  ⚠️  No locations found for {city}")
            continue

        sens_rows = []
        skipped   = 0

        for loc in locations:
            loc_id = loc.get("id")
            coords = loc.get("coordinates") or {}
            lat    = coords.get("latitude")
            lon    = coords.get("longitude")

            last     = loc.get("datetimeLast") or {}
            last_utc = last.get("utc") if isinstance(last, dict) else None
            last_dt  = pd.to_datetime(last_utc, utc=True) if last_utc else None

            if last_dt is None or last_dt < cutoff:
                skipped += 1
                continue

            for s in loc.get("sensors", []) or []:
                sensor_id = s.get("id")
                p_key     = normalize_param(s.get("parameter") or {})
                if p_key in TARGET_PARAMS and sensor_id and loc_id:
                    sens_rows.append({
                        "sensor_id":    int(sensor_id),
                        "location_id":  int(loc_id),
                        "city":         city,
                        "parameter":    p_key,
                        "lat":          lat,
                        "lon":          lon,
                        "locality":     loc.get("locality") or loc.get("city"),
                        "last_reported": last_utc,
                    })

        if sens_rows:
            df_sens = pd.DataFrame(sens_rows)
            con.execute("""
                INSERT OR IGNORE INTO raw.openaq_sensors
                    (sensor_id, location_id, city, parameter,
                     lat, lon, locality, last_reported)
                SELECT sensor_id, location_id, city, parameter,
                       lat, lon, locality, last_reported
                FROM df_sens
            """)
            all_sensors.extend(sens_rows)

        print(f"  ✅ {city}: {len(sens_rows)} active sensors "
              f"({skipped} inactive skipped)")
        time.sleep(REQUEST_SLEEP_S)

    print(f"\n✅ Discovery complete. {len(all_sensors)} active sensors.")
    return all_sensors


def _paginated_get_locations(
    session: requests.Session,
    bbox:    str,
) -> Tuple[List[Dict], bool]:
    out  = []
    page = 1
    while True:
        data, too_large = api_get(
            session, LOCATIONS_URL,
            {"bbox": bbox, "limit": PAGE_SIZE, "page": page}
        )
        if too_large or not data:
            break
        results = data.get("results", [])
        if not results:
            break
        out.extend(results)
        if len(results) < PAGE_SIZE:
            break
        page += 1
        time.sleep(REQUEST_SLEEP_S)
    return out, False


def load_sensors_from_motherduck(con, only_city: str = "") -> List[Dict]:
    query  = "SELECT * FROM raw.openaq_sensors"
    params = []
    if only_city:
        query += " WHERE city = ?"
        params.append(only_city)
    return con.execute(query, params).df().to_dict("records")


# ── fetch measurements ─────────────────────────────────────────────────────────
def already_loaded(con, sensor_id: int, date_str: str) -> bool:
    count = con.execute("""
        SELECT count(*)
        FROM raw.openaq_measurements
        WHERE sensor_id    = ?
          AND time_utc::DATE = ?::DATE
    """, [sensor_id, date_str]).fetchone()[0]
    return count > 0


def fetch_measurements(
    session:   requests.Session,
    sensor_id: int,
    date_str:  str,
) -> Optional[List[Dict]]:
    url    = SENSOR_HOURLY_URL.format(sensor_id=sensor_id)
    params = {
        "datetime_from": f"{date_str}T00:00:00Z",
        "datetime_to":   f"{date_str}T23:59:59Z",
        "limit":         PAGE_SIZE,
        "page":          1,
    }
    data, too_large = api_get(session, url, params)

    if too_large:
        print(f"  ⚠️  408 on sensor {sensor_id} {date_str} — skipping")
        return None
    if not data:
        return []
    return data.get("results", [])


def insert_measurements(con, rows: List[Dict], sensor: Dict) -> int:
    if not rows:
        return 0

    records = []
    for item in rows:
        period = item.get("period") or {}
        dt     = (period.get("datetimeFrom") or {}).get("utc") or item.get("datetime")
        val    = item.get("value")
        if dt is None or val is None:
            continue
        records.append({
            "sensor_id":   sensor["sensor_id"],
            "time_utc":    dt,
            "city":        sensor["city"],
            "location_id": sensor["location_id"],
            "parameter":   sensor["parameter"],
            "value":       round(float(val), 2),
            "lat":         sensor.get("lat"),
            "lon":         sensor.get("lon"),
            "locality":    sensor.get("locality"),
        })

    if not records:
        return 0

    df = pd.DataFrame(records)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["time_utc"])

    con.execute("""
        INSERT OR IGNORE INTO raw.openaq_measurements
            (sensor_id, time_utc, city, location_id, parameter,
             value, lat, lon, locality)
        SELECT sensor_id, time_utc, city, location_id, parameter,
               value, lat, lon, locality
        FROM df
    """)
    return len(df)


# ── main ingestion loop ────────────────────────────────────────────────────────
def run_ingestion(
    session:   requests.Session,
    con,
    sensors:   List[Dict],
    date_str:  str,
    only_city: str = "",
) -> None:
    filtered = [s for s in sensors if not only_city or s["city"] == only_city]
    total    = 0
    skipped  = 0

    print(f"\n📋 Fetching {date_str} for {len(filtered)} sensors")

    for sensor in filtered:
        sensor_id = sensor["sensor_id"]

        if already_loaded(con, sensor_id, date_str):
            skipped += 1
            continue

        rows = fetch_measurements(session, sensor_id, date_str)
        time.sleep(REQUEST_SLEEP_S)

        if rows is None:
            continue

        n      = insert_measurements(con, rows, sensor)
        total += n
        print(f"  ✅ sensor={sensor_id} ({sensor['parameter']}) "
              f"{sensor['city']} → {n} rows")

    print(f"\n✅ Done. Inserted {total:,} rows. "
          f"Skipped {skipped} already-loaded sensors.")


# ── CLI ────────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
    p = argparse.ArgumentParser(
        description="Ingest OpenAQ daily measurements into MotherDuck."
    )
    p.add_argument("--date",          default=yesterday,
                   help=f"Date to fetch (YYYY-MM-DD). Defaults to yesterday ({yesterday})")
    p.add_argument("--only-city",     default="",
                   help="Process one city only")
    p.add_argument("--buffer-m",      type=int, default=3_000)
    p.add_argument("--reset-sensors", action="store_true",
                   help="Clear saved sensors and re-discover")
    return p.parse_args()


# ── entry point ────────────────────────────────────────────────────────────────
def main() -> None:
    args    = parse_args()
    session = requests.Session()

    init_schema()

    with get_conn() as con:

        if args.reset_sensors:
            reset_sensors(con)

        # step 1: sensor discovery (first run only)
        if sensors_already_discovered(con):
            print("📡 Sensors already discovered — loading from MotherDuck")
            sensors = load_sensors_from_motherduck(con, only_city=args.only_city)
        else:
            cities_gdf = load_city_geoms(buffer_m=args.buffer_m)
            sensors    = discover_and_save_sensors(
                session, con, cities_gdf, only_city=args.only_city
            )

        print(f"📡 {len(sensors)} active sensors "
              f"({len(set(s['city'] for s in sensors))} cities)")

        if not sensors:
            print("⚠️  No active sensors found. Exiting.")
            return

        # step 2: fetch measurements
        run_ingestion(session, con, sensors, args.date, only_city=args.only_city)


if __name__ == "__main__":
    main()
