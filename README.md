Data engineering bootcamp final project at Le Wagon
# Liveable Neighbourhoods

A data engineering capstone project built as part of the **[Le Wagon Data Engineering Bootcamp](https://www.lewagon.com/)**.

The project measures **environmental liveability** across 42 European capital cities using air quality, temperature, and green space data — aggregated to H3 hexagonal cells and visualised in an interactive Streamlit dashboard.

**Author:** Madalina Gugulica — [LinkedIn](https://www.linkedin.com/in/madalina-gugulica-834656161/)

---

## Overview

Every H3 cell (resolution 7, ~1.2km²) in each city is assessed daily across three environmental dimensions:

| Dimension | Source | Coverage |
|---|---|---|
| 🌱 Green space | ESA WorldCover 2021 | All 5,590 cells (static) |
| 🌡️ Temperature & humidity | Open-Meteo forecast API | All 5,590 cells (daily) |
| 💨 Air quality (PM2.5, NO2, O3) | OpenAQ + Open-Meteo fallback | All 5,590 cells (daily) |

> **Note:** This project focuses on environmental indicators as a data engineering showcase. A complete urban liveability index would additionally incorporate social, economic and infrastructure indicators (transport access, walkability, housing affordability, safety, etc.) which are beyond the scope of this project.

Air quality uses a 3-tier priority system per cell:
1. **Direct** — OpenAQ sensor inside the cell
2. **Neighbor** — average of sensors in the 6 surrounding cells
3. **Fallback** — Open-Meteo model data (ensures full coverage for every cell)

---

## Architecture
```
GitHub Actions (daily 06:00 UTC)
  open_aq_bbox.py  ──────────────────────────────► MotherDuck
  open_meteo.py    ──────────────────────────────► md:liveable
  dbt run + test   ◄──────────────────────────────────────────
                                    |
                                    v
                         Streamlit Community Cloud
                         (interactive H3 hex map)
```

ELT flow:
```
Extract                Load                  Transform
OpenAQ API      ──►  raw.openaq_*      ──►  staging → intermediate → marts
Open-Meteo API  ──►  raw.openmeteo_*
ESA WorldCover  ──►  raw.all_capitals_h3
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Ingestion | Python, requests, openmeteo-requests |
| Storage | MotherDuck (cloud DuckDB) |
| Transformation | dbt-duckdb |
| Orchestration | GitHub Actions |
| Spatial indexing | H3 (Uber) |
| Dashboard | Streamlit |
| Dependency management | Poetry |

---

## Data Sources

- **[ESA WorldCover 2021](https://esa-worldcover.org/)** — 10m resolution land cover for all of Europe. Processed into H3 cells to compute green space fraction per neighbourhood.
- **[OpenAQ v3 API](https://api.openaq.org/)** — Real-time air quality sensors across European cities. PM2.5, NO2 and O3 measurements fetched daily.
- **[Open-Meteo](https://open-meteo.com/)** — Free weather forecast and air quality API. Used for temperature/humidity and as air quality fallback for cells without nearby sensors.

---

## Project Structure
```
liveable-neighborhoods/
├── .github/
│   └── workflows/
│       └── elt.yml                  # daily ELT pipeline
├── src/
│   ├── data_ingestion/
│   │   ├── db/
│   │   │   └── connection.py        # MotherDuck connection + schema DDL
│   │   ├── landcover/
│   │   │   └── esa_worldcover/      # ESA processing + load to MotherDuck
│   │   ├── open_aq_bbox.py          # OpenAQ daily ingestion
│   │   └── open_meteo.py            # Open-Meteo daily ingestion
│   ├── dbt/
│   │   ├── models/
│   │   │   ├── staging/             # clean and cast raw tables
│   │   │   ├── intermediate/        # H3 spatial joins and coverage logic
│   │   │   └── marts/               # final tables for dashboard
│   │   ├── dbt_project.yml
│   │   ├── profiles.yml
│   │   └── packages.yml
│   ├── orchestration/               # Airflow DAGs (local learning)
│   └── streamlit/                   # dashboard app
├── data/
│   └── raw/                         # local data files (gitignored)
├── pyproject.toml
└── README.md
```

---

## dbt Model Lineage
```
raw.all_capitals_h3       raw.openaq_*         raw.openmeteo_*
        │                      │                      │
        ▼                      ▼                      ▼
stg_esa__h3_landcover   stg_openaq__measurements  stg_openmeteo__weather
                                 │                stg_openmeteo__air_quality
                                 ▼
                        int_sensors_to_h3
                                 │
                                 ▼
                        int_aq_coverage
                        (DIRECT / NEIGHBOR / NONE)
                                 │
             ┌───────────────────┼──────────────────┐
             ▼                   ▼                  ▼
  mart_h3_greenness  mart_h3_air_quality_hourly  mart_h3_weather_hourly
             │                   │                  │
             └───────────────────┼──────────────────┘
                                 ▼
                         mart_h3_hourly
                    (primary Streamlit mart)
```

---

## Getting Started

### Prerequisites

- Python 3.12+
- [Poetry](https://python-poetry.org/)
- [MotherDuck account](https://motherduck.com/) — free tier
- [OpenAQ API key](https://api.openaq.org/) — free tier

### Setup
```bash
git clone https://github.com/your-username/liveable-neighborhoods.git
cd liveable-neighborhoods
poetry install
cp .env.example .env
# fill in MOTHERDUCK_TOKEN and OPENAQ_API_KEY
```

### Initialise the database
```bash
# create the liveable database in the MotherDuck UI first, then:
poetry run python src/data_ingestion/db/connection.py

# load ESA WorldCover (one-time)
poetry run python src/data_ingestion/landcover/esa_worldcover/load_to_motherduck.py
```

### Run ingestion manually
```bash
# fetch yesterday's data for all cities
poetry run python src/data_ingestion/open_aq_bbox.py
poetry run python src/data_ingestion/open_meteo.py

# backfill a specific date
poetry run python src/data_ingestion/open_aq_bbox.py --date 2025-07-15
poetry run python src/data_ingestion/open_meteo.py   --date 2025-07-15

# test on one city
poetry run python src/data_ingestion/open_aq_bbox.py --only-city Berlin
```

### Run dbt transforms
```bash
poetry run dbt deps  --project-dir src/dbt --profiles-dir src/dbt
poetry run dbt run   --project-dir src/dbt --profiles-dir src/dbt
poetry run dbt test  --project-dir src/dbt --profiles-dir src/dbt
```

---

## GitHub Actions

The pipeline runs automatically every day at 06:00 UTC via `.github/workflows/elt.yml`.

To trigger manually: **Actions → Daily ELT Pipeline → Run workflow**

Secrets required:
- `MOTHERDUCK_TOKEN`
- `OPENAQ_API_KEY`

---

## Airflow (Local)

A local Airflow setup mirrors the GitHub Actions pipeline as a learning exercise.
```bash
cd src/orchestration
docker-compose up -d
# open http://localhost:8080
```

---

## Dashboard

Queries `marts.mart_h3_hourly` directly from MotherDuck.

Features:
- Interactive H3 hex map per city
- Air quality overlay (PM2.5, NO2, O3)
- Temperature and humidity overlay
- Green space index overlay
- Data source indicator per cell (OpenAQ direct / neighbor / Open-Meteo fallback)

---

## Limitations and Future Work

- OpenAQ free tier limits discovery to recently active sensors — some cities have sparse coverage
- ESA WorldCover data is from 2021 — land cover changes since then are not reflected
- H3 resolution 7 (~1.2km²) is city-block scale — not fine enough for individual streets
- A full liveability index would incorporate additional dimensions: transport access, walkability, housing affordability, safety and healthcare