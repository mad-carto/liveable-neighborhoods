"""
OpenAQ hourly ingestion (LOCAL, rate-limit + timeout safe)

What it does
- Builds a per-city bbox from your ESA H3 geometries (all_capitals_h3.parquet)
- Discovers OpenAQ locations + sensors in that bbox
- Filters sensors to: pm25, no2, o3
- Fetches HOURLY measurements, but in SMALL TIME CHUNKS (default: 7 days)
  to avoid 408/timeouts on month-long queries
- Saves locally as Parquet partitions:
    data/raw/open_aq/locations/city=<slug>/locations.parquet
    data/raw/open_aq/sensors/city=<slug>/sensors.parquet
    data/raw/open_aq/measurements_hourly/city=<slug>/<YYYY-MM>.parquet

Run examples
- One city, dev cap:
  poetry run python src/data_ingestion/open_aq_bbox.py --only-city "Berlin" --max-sensors-per-city 10
- All cities (be mindful of API limits):
  poetry run python src/data_ingestion/open_aq_bbox.py
"""

from __future__ import annotations

import os
import time
import argparse
from pathlib import Path
from typing import Dict, List, Tuple, Iterable

import pandas as pd
import geopandas as gpd
import requests
from dotenv import load_dotenv


# -----------------------------------------------------
# LOAD ENV VARIABLES
# -----------------------------------------------------
load_dotenv()
API_KEY = os.getenv("OPENAQ_API_KEY")
if not API_KEY:
    raise ValueError("OPENAQ_API_KEY not found in environment (.env or env var)")


# -----------------------------------------------------
# OpenAQ endpoints
# -----------------------------------------------------
BASE_URL = "https://api.openaq.org/v3"
LOCATIONS_URL = f"{BASE_URL}/locations"
SENSOR_HOURLY_URL_TMPL = f"{BASE_URL}/sensors/{{sensor_id}}/measurements/hourly"


# -----------------------------------------------------
# CONFIG
# -----------------------------------------------------
DEFAULT_DATE_FROM = "2025-07-01T00:00:00Z"
DEFAULT_DATE_TO = "2025-08-01T00:00:00Z"

# IMPORTANT: smaller pages reduce 408/timeouts
DEFAULT_LIMIT = 200  # try 100 if still unstable

# Chunking avoids server timeouts on big ranges
CHUNK_DAYS = 7

# Target pollutants (normalized keys we store)
TARGET_KEYS = {"pm25", "no2", "o3"}


# -----------------------------------------------------
# Repo paths (repo-root anchored)
# -----------------------------------------------------
def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for p in [start] + list(start.parents):
        if (p / "pyproject.toml").exists():
            return p
    raise RuntimeError("Could not find repo root (pyproject.toml not found).")


REPO_ROOT = find_repo_root(Path(__file__))

ESA_ALL = (
    REPO_ROOT
    / "data"
    / "raw"
    / "esa_worldcover"
    / "year=2021"
    / "all_capitals_h3.parquet"
)

OUT_BASE = REPO_ROOT / "data" / "raw" / "open_aq"
OUT_LOC = OUT_BASE / "locations"
OUT_SENS = OUT_BASE / "sensors"
OUT_MEAS = OUT_BASE / "measurements_hourly"
OUT_LOC.mkdir(parents=True, exist_ok=True)
OUT_SENS.mkdir(parents=True, exist_ok=True)
OUT_MEAS.mkdir(parents=True, exist_ok=True)


def slugify(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in s).strip("_")


# -----------------------------------------------------
# Rate-limit helpers
# -----------------------------------------------------
def _sleep_from_headers(resp: requests.Response) -> None:
    """
    OpenAQ provides x-ratelimit-* headers.
    If remaining is low, sleep until reset.
    """
    remaining = resp.headers.get("x-ratelimit-remaining")
    reset = resp.headers.get("x-ratelimit-reset")

    try:
        remaining_i = int(remaining) if remaining is not None else None
        reset_i = int(reset) if reset is not None else None
    except ValueError:
        remaining_i, reset_i = None, None

    if remaining_i is not None and remaining_i <= 1 and reset_i is not None:
        sleep_s = max(reset_i, 1)
        print(f"⏳ Rate-limit near exhausted. Sleeping {sleep_s}s until reset...")
        time.sleep(sleep_s)


def api_get(
    session: requests.Session,
    url: str,
    headers: Dict[str, str],
    params: Dict,
    max_retries: int = 10,
) -> Dict:
    """
    Robust GET:
    - retries 429 with reset header
    - retries 408/5xx with exponential backoff
    - retries client-side timeouts
    """
    backoff = 3
    last_err = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = session.get(url, headers=headers, params=params, timeout=60)
        except requests.exceptions.Timeout as e:
            last_err = f"timeout: {e}"
            print(f"⏳ Request timed out. Sleeping {backoff}s (attempt {attempt}/{max_retries})...")
            time.sleep(backoff)
            backoff = min(backoff * 2, 180)
            continue

        if resp.status_code == 429:
            reset = resp.headers.get("x-ratelimit-reset")
            sleep_s = int(reset) if reset and reset.isdigit() else backoff
            sleep_s = max(sleep_s, 10)
            print(f"⏳ 429 Too Many Requests. Sleeping {sleep_s}s (attempt {attempt}/{max_retries})...")
            time.sleep(sleep_s)
            backoff = min(backoff * 2, 180)
            continue

        if resp.status_code in (408, 500, 502, 503, 504):
            last_err = f"{resp.status_code}: {resp.text[:200]}"
            print(f"⏳ HTTP {resp.status_code}. Sleeping {backoff}s (attempt {attempt}/{max_retries})...")
            time.sleep(backoff)
            backoff = min(backoff * 2, 180)
            continue

        resp.raise_for_status()
        _sleep_from_headers(resp)

        data = resp.json()
        return data if isinstance(data, dict) else {}

    raise RuntimeError(f"Failed after retries. Last error: {last_err}")


def paginated_get(
    session: requests.Session,
    url: str,
    headers: Dict[str, str],
    params: Dict,
    result_key: str = "results",
) -> List[Dict]:
    out: List[Dict] = []
    page = 1

    while True:
        p = dict(params)
        p["page"] = page
        data = api_get(session, url, headers, p)

        results = data.get(result_key, [])
        if not results:
            break

        out.extend(results)

        if len(results) < int(p.get("limit", DEFAULT_LIMIT)):
            break

        page += 1

    return out


# -----------------------------------------------------
# Geometry: bbox per city from ESA H3 geometries
# -----------------------------------------------------
def load_city_geoms(buffer_m: int = 3000) -> gpd.GeoDataFrame:
    """
    One buffered geometry per city from your ESA H3 hex polygons.
    Buffer is in meters (done in EPSG:3857), then returned as EPSG:4326.
    """
    if not ESA_ALL.exists():
        raise FileNotFoundError(f"Missing ESA file: {ESA_ALL}")

    gdf = gpd.read_parquet(ESA_ALL)

    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    elif str(gdf.crs) != "EPSG:4326":
        gdf = gdf.to_crs("EPSG:4326")

    cities = gdf[["city", "geometry"]].dissolve(by="city").reset_index()

    cities_3857 = cities.to_crs(3857)
    cities_3857["geometry"] = cities_3857.geometry.buffer(buffer_m)
    return cities_3857.to_crs(4326)


def city_bbox_str(city_geom) -> str:
    minx, miny, maxx, maxy = city_geom.bounds
    return f"{minx},{miny},{maxx},{maxy}"


# -----------------------------------------------------
# Locations + sensors extraction
# -----------------------------------------------------
def _normalize_param_key(param_obj: Dict) -> str | None:
    """
    Normalize OpenAQ parameter info into one of: pm25/no2/o3 (or None).
    """
    name = (param_obj.get("name") or "").lower()
    disp = (param_obj.get("displayName") or "").lower()

    name_norm = name.replace("_", "").replace(".", "")
    disp_norm = disp.replace(" ", "")

    if "pm25" in name_norm or "pm2.5" in disp_norm or ("pm2" in disp_norm and "5" in disp_norm):
        return "pm25"
    if "no2" in name_norm or "no₂" in disp_norm:
        return "no2"
    if "o3" in name_norm or "o₃" in disp_norm:
        return "o3"
    return None


def extract_target_sensors_from_locations(locations: List[Dict]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    From /locations results, extract:
    - locations table
    - sensors table (filtered to pm25/no2/o3)
    """
    loc_rows: List[Dict] = []
    sens_rows: List[Dict] = []

    for loc in locations:
        loc_id = loc.get("id")
        coords = loc.get("coordinates") or {}
        loc_rows.append(
            {
                "location_id": loc_id,
                "location_name": loc.get("name"),
                "locality": loc.get("locality") or loc.get("city") or "unknown",
                "country": loc.get("country"),
                "lat": coords.get("latitude"),
                "lon": coords.get("longitude"),
            }
        )

        for s in loc.get("sensors", []) or []:
            sensor_id = s.get("id")
            p = s.get("parameter") or {}
            p_key = _normalize_param_key(p)
            if p_key in TARGET_KEYS and sensor_id is not None and loc_id is not None:
                sens_rows.append(
                    {
                        "sensor_id": int(sensor_id),
                        "location_id": int(loc_id),
                        "parameter": p_key,
                    }
                )

    df_loc = pd.DataFrame(loc_rows)
    if not df_loc.empty and "location_id" in df_loc.columns:
        df_loc = df_loc.drop_duplicates(subset=["location_id"])

    df_sens = pd.DataFrame(sens_rows)
    if not df_sens.empty:
        df_sens = df_sens.drop_duplicates(subset=["sensor_id", "location_id", "parameter"])

    return df_loc, df_sens


# -----------------------------------------------------
# Time helpers
# -----------------------------------------------------
def month_keys(date_from: str, date_to: str) -> List[str]:
    start = pd.to_datetime(date_from, utc=True)
    end = pd.to_datetime(date_to, utc=True)
    return pd.period_range(start=start, end=end, freq="M").astype(str).tolist()


def month_window(ym: str, overall_from: str, overall_to: str) -> tuple[str, str]:
    ms = pd.Period(ym).start_time.tz_localize("UTC")
    me = pd.Period(ym).end_time.tz_localize("UTC")

    o_from = pd.to_datetime(overall_from, utc=True)
    o_to = pd.to_datetime(overall_to, utc=True)

    start = max(ms, o_from)
    end = min(me, o_to)

    return (
        start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def iter_time_chunks(date_from: str, date_to: str, days: int = CHUNK_DAYS) -> Iterable[tuple[str, str]]:
    """
    Yield (chunk_from, chunk_to) in UTC Z format.
    Chunking prevents large requests that often 408/timeout.
    """
    start = pd.to_datetime(date_from, utc=True)
    end = pd.to_datetime(date_to, utc=True)

    cur = start
    while cur < end:
        nxt = min(cur + pd.Timedelta(days=days), end)
        yield (
            cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
            nxt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        cur = nxt


# -----------------------------------------------------
# Measurements fetching
# -----------------------------------------------------
def fetch_sensor_hourly(
    session: requests.Session,
    headers: Dict[str, str],
    sensor_id: int,
    date_from: str,
    date_to: str,
) -> List[Dict]:
    url = SENSOR_HOURLY_URL_TMPL.format(sensor_id=sensor_id)
    params = {"date_from": date_from, "date_to": date_to, "limit": DEFAULT_LIMIT}
    return paginated_get(session, url, headers, params, result_key="results")


# -----------------------------------------------------
# Save helpers
# -----------------------------------------------------
def save_city_tables(city_slug: str, df_loc: pd.DataFrame, df_sens: pd.DataFrame) -> None:
    loc_dir = OUT_LOC / f"city={city_slug}"
    sens_dir = OUT_SENS / f"city={city_slug}"
    loc_dir.mkdir(parents=True, exist_ok=True)
    sens_dir.mkdir(parents=True, exist_ok=True)

    df_loc.to_parquet(loc_dir / "locations.parquet", index=False)
    df_sens.to_parquet(sens_dir / "sensors.parquet", index=False)

    print(f"✅ saved locations: {loc_dir / 'locations.parquet'} rows={len(df_loc):,}")
    print(f"✅ saved sensors:    {sens_dir / 'sensors.parquet'} rows={len(df_sens):,}")


def measurements_partition_path(city_slug: str, ym: str) -> Path:
    return OUT_MEAS / f"city={city_slug}" / f"{ym}.parquet"


# -----------------------------------------------------
# Main ingestion per city
# -----------------------------------------------------
def ingest_city_openaq(
    session: requests.Session,
    headers: Dict[str, str],
    city: str,
    geom,
    date_from: str,
    date_to: str,
    max_sensors_per_city: int = 0,
) -> None:
    city_slug = slugify(city)
    bbox = city_bbox_str(geom)

    print(f"\n🏙️  City={city} bbox={bbox}")

    # 1) discover locations (bbox)
    locations = paginated_get(
        session,
        LOCATIONS_URL,
        headers,
        params={"bbox": bbox, "limit": DEFAULT_LIMIT},
        result_key="results",
    )

    if not locations:
        print(f"⚠️ No OpenAQ locations found for {city}")
        return

    df_loc, df_sens = extract_target_sensors_from_locations(locations)
    save_city_tables(city_slug, df_loc, df_sens)

    if df_sens.empty:
        print(f"⚠️ No target sensors (pm25/no2/o3) found for {city}")
        return

    # join coords onto sensors
    df_sens = df_sens.merge(
        df_loc[["location_id", "lat", "lon", "locality"]],
        on="location_id",
        how="left",
    )

    if max_sensors_per_city and len(df_sens) > max_sensors_per_city:
        df_sens = df_sens.head(max_sensors_per_city)
        print(f"🧪 Capped sensors to {max_sensors_per_city} for dev mode.")

    # 2) month partitions
    out_dir = OUT_MEAS / f"city={city_slug}"
    out_dir.mkdir(parents=True, exist_ok=True)

    for ym in month_keys(date_from, date_to):
        out_path = measurements_partition_path(city_slug, ym)
        if out_path.exists():
            print(f"⏭️  measurements {city} {ym} exists, skipping")
            continue

        m_from, m_to = month_window(ym, date_from, date_to)
        print(f"📦 Ingesting OpenAQ hourly {city} month={ym} ({m_from} → {m_to})")

        rows: List[Dict] = []

        for r in df_sens.itertuples(index=False):
            sensor_id = int(r.sensor_id)
            param = r.parameter
            loc_id = int(r.location_id) if pd.notna(r.location_id) else None

            # Chunk the month into smaller windows to avoid 408/timeouts
            sensor_results: List[Dict] = []
            try:
                for c_from, c_to in iter_time_chunks(m_from, m_to, days=CHUNK_DAYS):
                    sensor_results.extend(fetch_sensor_hourly(session, headers, sensor_id, c_from, c_to))
            except Exception as e:
                print(f"⚠️ Skipping sensor {sensor_id} ({param}) for {city} {ym}: {e}")
                continue

            for it in sensor_results:
                dt = (it.get("period") or {}).get("datetimeFrom", {}).get("utc") or it.get("datetime")
                val = it.get("value")
                unit = it.get("unit")

                rows.append(
                    {
                        "city": city,
                        "sensor_id": sensor_id,
                        "location_id": loc_id,
                        "parameter": param,
                        "time_utc": dt,
                        "value": val,
                        "unit": unit,
                        "lat": r.lat,
                        "lon": r.lon,
                        "locality": r.locality,
                    }
                )

        df = pd.DataFrame(rows)
        if not df.empty:
            df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True, errors="coerce")

        df.to_parquet(out_path, index=False)
        print(f"✅ saved {out_path} rows={len(df):,}")


# -----------------------------------------------------
# CLI
# -----------------------------------------------------
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--date-from", default=DEFAULT_DATE_FROM)
    p.add_argument("--date-to", default=DEFAULT_DATE_TO)
    p.add_argument("--buffer-m", type=int, default=3000, help="buffer city geometry before bbox (meters)")
    p.add_argument("--only-city", default="", help="process one city exactly")
    p.add_argument("--max-cities", type=int, default=0, help="0=all; otherwise process N then exit")
    p.add_argument("--max-sensors-per-city", type=int, default=0, help="dev cap to avoid long runs")
    p.add_argument("--chunk-days", type=int, default=CHUNK_DAYS, help="days per request chunk (avoid 408)")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    headers = {"X-API-Key": API_KEY}
    session = requests.Session()

    cities_gdf = load_city_geoms(buffer_m=args.buffer_m)

    processed = 0
    for row in cities_gdf.itertuples(index=False):
        city = row.city

        if args.only_city and city != args.only_city:
            continue

        ingest_city_openaq(
            session=session,
            headers=headers,
            city=city,
            geom=row.geometry,
            date_from=args.date_from,
            date_to=args.date_to,
            max_sensors_per_city=args.max_sensors_per_city,
        )

        processed += 1
        if args.max_cities and processed >= args.max_cities:
            print(f"\n🛑 Reached --max-cities={args.max_cities}. Exiting.")
            break

    print("\n🎉 OpenAQ ingestion complete.")


if __name__ == "__main__":
    main()
