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
DATABASE_NAME = os.environ.get("MOTHERDUCK_DATABASE", "liveable")


def get_conn_str() -> str:
    token = os.environ.get("MOTHERDUCK_TOKEN")
    if not token:
        raise ValueError(
            "MOTHERDUCK_TOKEN not set. "
            "Add it to your .env file or export it as an environment variable."
        )
    return f"md:{DATABASE_NAME}?motherduck_token={token}"


# ── connection factory ─────────────────────────────────────────────────────────
@contextmanager
def get_conn(read_only: bool = False):
    """
    Yield a MotherDuck connection.
    H3 is available server-side — no local extension needed.

        with get_conn() as con:
            con.execute("SELECT count(*) FROM raw.openaq_measurements").fetchone()
    """
    con = duckdb.connect(get_conn_str(), read_only=read_only)
    try:
        yield con
    finally:
        con.close()


# ── schema DDL ─────────────────────────────────────────────────────────────────
_DDL = """
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.all_capitals_h3 (
    city            VARCHAR NOT NULL,
    h3_cell         VARCHAR NOT NULL,
    trees_m2        DOUBLE,
    shrubland_m2    DOUBLE,
    grassland_m2    DOUBLE,
    cropland_m2     DOUBLE,
    built_m2        DOUBLE,
    bare_m2         DOUBLE,
    water_m2        DOUBLE,
    wetland_m2      DOUBLE,
    nodata_m2       DOUBLE,
    lichen_m2       DOUBLE,
    snow_m2         DOUBLE,
    green_m2        DOUBLE,
    total_m2        DOUBLE,
    green_fraction  DOUBLE,
    lat             DOUBLE,
    lon             DOUBLE,
    PRIMARY KEY (city, h3_cell)
);

CREATE TABLE IF NOT EXISTS raw.openaq_sensors (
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
    pm10                DOUBLE,
    nitrogen_dioxide    DOUBLE,
    ozone               DOUBLE,
    sulphur_dioxide     DOUBLE,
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
    Create and migrate raw tables in MotherDuck.
    Safe to run multiple times: table creation is IF NOT EXISTS and
    additive migrations use ADD COLUMN IF NOT EXISTS.
    Call this once before any ingestion run.
    """
    con = duckdb.connect(get_conn_str())
    try:
        for stmt in _DDL.split(";"):
            stmt = stmt.strip()
            if stmt:
                con.execute(stmt)
        con.execute("""
            ALTER TABLE raw.openmeteo_air_quality
            ADD COLUMN IF NOT EXISTS pm10 DOUBLE
        """)
        con.execute("""
            ALTER TABLE raw.openmeteo_air_quality
            ADD COLUMN IF NOT EXISTS sulphur_dioxide DOUBLE
        """)
        con.execute("""
            ALTER TABLE raw.all_capitals_h3
            ADD COLUMN IF NOT EXISTS green_fraction DOUBLE
        """)
        con.execute("""
            ALTER TABLE raw.all_capitals_h3
            ADD COLUMN IF NOT EXISTS green_m2 DOUBLE
        """)
        con.execute("""
            ALTER TABLE raw.all_capitals_h3
            ADD COLUMN IF NOT EXISTS total_m2 DOUBLE
        """)
        print(f"✅ Schema initialised in MotherDuck (md:{DATABASE_NAME} → raw.*)")
    finally:
        con.close()


def reset_database() -> None:
    """
    Drop this project's MotherDuck schemas and recreate the raw schema.
    This deletes ingested raw data and dbt outputs, but leaves the database itself.
    """
    con = duckdb.connect(get_conn_str())
    try:
        for schema in ("marts", "intermediate", "raw"):
            con.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            print(f"🗑️  Dropped schema if it existed: {schema}")
    finally:
        con.close()

    init_schema()


if __name__ == "__main__":
    # poetry run python src/data_ingestion/db/connection.py
    # poetry run python src/data_ingestion/db/connection.py --reset
    import argparse

    parser = argparse.ArgumentParser(description="Initialize or reset MotherDuck schemas.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop raw/intermediate/marts schemas before recreating raw tables.",
    )
    args = parser.parse_args()

    if args.reset:
        reset_database()
    else:
        init_schema()
