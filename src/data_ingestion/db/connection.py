"""
src/data_ingestion/db/connection.py
====================================
Central MotherDuck connection for all ingestion scripts.

Usage
-----
    from data_ingestion.db.connection import get_conn, init_schema

    with get_conn() as con:
        con.execute("INSERT INTO raw.openaq_measurements ...")

    init_schema()  # call once at pipeline startup
"""

from __future__ import annotations

import os
from contextlib import contextmanager

import duckdb
from dotenv import load_dotenv

load_dotenv()

# ── connection ─────────────────────────────────────────────────────────────────
_TOKEN = os.environ.get("MOTHERDUCK_TOKEN")
if not _TOKEN:
    raise ValueError(
        "MOTHERDUCK_TOKEN not set. "
        "Add it to your .env file or export it as an environment variable."
    )

CONN_STR = f"md:liveable?motherduck_token={_TOKEN}"


# ── connection factory ─────────────────────────────────────────────────────────
@contextmanager
def get_conn(read_only: bool = False):
    """
    Yield a MotherDuck connection.
    H3 is available server-side — no local extension needed.

        with get_conn() as con:
            con.execute("SELECT count(*) FROM raw.openaq_measurements").fetchone()
    """
    con = duckdb.connect(CONN_STR, read_only=read_only)
    try:
        yield con
    finally:
        con.close()


# ── schema DDL ─────────────────────────────────────────────────────────────────
_DDL = """
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.esa_h3_landcover (
    city            VARCHAR     NOT NULL,
    h3_cell         VARCHAR     NOT NULL,
    h3_resolution   UTINYINT,
    lc_class        UTINYINT    NOT NULL,
    lc_label        VARCHAR,
    area_m2         DOUBLE,
    area_fraction   DOUBLE,
    lat             DOUBLE,
    lon             DOUBLE,
    PRIMARY KEY (city, h3_cell, lc_class)
);

CREATE TABLE IF NOT EXISTS raw.openaq_locations (
    location_id     INTEGER     NOT NULL PRIMARY KEY,
    city            VARCHAR,
    location_name   VARCHAR,
    locality        VARCHAR,
    country         VARCHAR,
    lat             DOUBLE,
    lon             DOUBLE,
    ingested_at     TIMESTAMPTZ DEFAULT now()
);

CREATE OR REPLACE TABLE raw.openaq_sensors (
    sensor_id       INTEGER     NOT NULL PRIMARY KEY,
    location_id     INTEGER,
    city            VARCHAR,
    parameter       VARCHAR,
    lat             DOUBLE,
    lon             DOUBLE,
    locality        VARCHAR,
    last_reported   TIMESTAMPTZ,
    ingested_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.openaq_measurements (
    sensor_id       INTEGER     NOT NULL,
    time_utc        TIMESTAMPTZ NOT NULL,
    city            VARCHAR,
    location_id     INTEGER,
    parameter       VARCHAR,
    value           DOUBLE,
    unit            VARCHAR,
    lat             DOUBLE,
    lon             DOUBLE,
    locality        VARCHAR,
    PRIMARY KEY (sensor_id, time_utc)
);

CREATE TABLE IF NOT EXISTS raw.openmeteo_weather (
    city                    VARCHAR     NOT NULL,
    h3_cell                 VARCHAR     NOT NULL,
    time_utc                TIMESTAMPTZ NOT NULL,
    temperature_2m          DOUBLE,
    apparent_temperature    DOUBLE,
    relative_humidity_2m    DOUBLE,
    PRIMARY KEY (city, h3_cell, time_utc)
);

CREATE TABLE IF NOT EXISTS raw.openmeteo_air_quality (
    city                VARCHAR     NOT NULL,
    h3_cell             VARCHAR     NOT NULL,
    time_utc            TIMESTAMPTZ NOT NULL,
    pm2_5               DOUBLE,
    nitrogen_dioxide    DOUBLE,
    ozone               DOUBLE,
    PRIMARY KEY (city, h3_cell, time_utc)
);

CREATE TABLE IF NOT EXISTS raw.openaq_ingest_checkpoint (
    sensor_id       INTEGER     NOT NULL,
    city            VARCHAR     NOT NULL,
    parameter       VARCHAR     NOT NULL,
    chunk_date      DATE        NOT NULL,
    fetched_at      TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (sensor_id, parameter, chunk_date)
);
"""


def init_schema() -> None:
    """
    Create all raw tables in MotherDuck if they don't exist.
    Safe to run multiple times — all statements use IF NOT EXISTS.
    Call this once before any ingestion run.
    """
    con = duckdb.connect(CONN_STR)
    try:
        for stmt in _DDL.split(";"):
            stmt = stmt.strip()
            if stmt:
                con.execute(stmt)
        print("✅ Schema initialised in MotherDuck (md:liveable → raw.*)")
    finally:
        con.close()


def get_completed_chunks(con: duckdb.DuckDBPyConnection) -> set[tuple]:
    """
    Returns a set of (sensor_id, parameter, chunk_date) tuples
    that have already been successfully fetched.
    Used by open_aq_bbox.py to skip already-completed work.

        completed = get_completed_chunks(con)
        if (sensor_id, parameter, chunk_date) in completed:
            continue
    """
    rows = con.execute("""
        SELECT sensor_id, parameter, chunk_date::VARCHAR
        FROM raw.openaq_ingest_checkpoint
    """).fetchall()
    return set(rows)


def mark_chunk_done(
    con: duckdb.DuckDBPyConnection,
    sensor_id: int,
    city: str,
    parameter: str,
    chunk_date: str,
) -> None:
    """
    Record a successfully fetched (sensor, parameter, date) chunk.
    Called immediately after each successful API fetch + INSERT.

        mark_chunk_done(con, sensor_id=123, city="Berlin",
                        parameter="pm25", chunk_date="2025-07-01")
    """
    con.execute("""
        INSERT OR IGNORE INTO raw.openaq_ingest_checkpoint
            (sensor_id, city, parameter, chunk_date, fetched_at)
        VALUES (?, ?, ?, ?, now())
    """, [sensor_id, city, parameter, chunk_date])


def is_july_complete(con: duckdb.DuckDBPyConnection, expected_sensors: list[dict]) -> bool:
    """
    Returns True if every (sensor_id, parameter, chunk_date) combination
    for July 2025 has been marked done in the checkpoint table.

    Used by the GitHub Actions workflow to decide whether to trigger dbt.

        if is_july_complete(con, sensors):
            run_dbt()
    """
    # Build the full expected set: every sensor × every day in July
    import pandas as pd
    july_dates = pd.date_range("2025-07-01", "2025-07-31", freq="D").strftime("%Y-%m-%d").tolist()

    expected = {
        (s["sensor_id"], s["parameter"], d)
        for s in expected_sensors
        for d in july_dates
    }

    completed = get_completed_chunks(con)
    remaining = expected - completed

    total     = len(expected)
    done      = len(expected) - len(remaining)
    pct       = done / total * 100 if total else 0

    print(f"📊 Checkpoint progress: {done:,}/{total:,} chunks ({pct:.1f}%)")

    return len(remaining) == 0


if __name__ == "__main__":
    # poetry run python src/data_ingestion/db/connection.py
    init_schema()