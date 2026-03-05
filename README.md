Data engineering bootcamp final project at Le Wagon
# Liveable Neighbourhoods

A data engineering capstone project built as part of the **[Le Wagon Data Engineering Bootcamp](https://www.lewagon.com/)**.

The project measures **environmental liveability** across 42 European capital cities using air quality and greenness index — aggregated to H3 hexagonal cells and visualised in an interactive Streamlit dashboard.

**Author:** Madalina Gugulica — [LinkedIn](https://www.linkedin.com/in/madalina-gugulica-834656161/)

---

## Overview

Every H3 cell (resolution 7, ~1.2km²) in each city is assessed daily across 2 environmental dimensions:

| Dimension | Source 
|---|---|
| 🌱 Greenness Index | ESA WorldCover 2021 
| 💨 European Air Quality Index (NO2, PM10, PM2.5, S03, O3) | OpenAQ + Open-Meteo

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
