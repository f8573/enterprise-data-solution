# Enterprise Data Solution: System Design and Architecture

## 1. Purpose
This document describes the current system architecture for the Enterprise Data Solution, including spatial ETL, temporal modeling, warehouse schema, and operational execution paths.

## 2. System Context
- **Primary objective**: integrate transportation, health, socioeconomic, and simulation-support datasets into a time-aware PostGIS warehouse.
- **Project location**: `c:\Users\James\Downloads\enterprise-data-solution`
- **Core runtime**: Python 3.10, PostgreSQL/PostGIS.

## 3. High-Level Architecture
1. **Raw Data Layer (`Data/`)**
   - Source files (GTFS, GHCN weather CSVs, LAUS XLSX, ridership XLSX, shapefiles, geopackage, census files).
2. **Processing Layer (`process_data.py`)**
   - Normalizes source formats.
   - Produces curated outputs in `output/` (spatial files + temporal CSV artifacts).
3. **Warehouse Layer (`schema.sql` + `load_data.py`)**
   - Persists spatial and temporal entities in Postgres/PostGIS.
   - Adds conformed temporal backbone and cross-domain metadata.
4. **Reporting Layer**
   - `output/data_modeling_report.txt`
   - Temporal coverage metadata in `output/dataset_asof.csv`.

## 4. Core Components
- `process_data.py`
  - Spatial processing for counties/roads/tracts/block groups.
  - GTFS temporal materialization:
    - `output/gtfs_service_dates.csv`
    - `output/gtfs_stop_events.csv`
  - Monthly period materialization:
    - `output/laus_county.csv`
    - `output/transit_ridership.csv`
  - Dataset coverage registry:
    - `output/dataset_asof.csv`
- `load_data.py`
  - Loads spatial base tables.
  - Loads temporal dimensions and temporal facts/bridges.
  - Applies temporal quality handling:
    - road sentinel date normalization
    - roundabout opening-year quality flags
  - Validates cross-domain coverage overlap.
- `schema.sql`
  - Conformed temporal model:
    - `dim_date`
    - `dim_time`
    - `dataset_asof`
  - GTFS temporal model:
    - `bridge_gtfs_service_date`
    - `fact_gtfs_stop_event`
  - Coarse-grain period model:
    - `laus_county`
    - `transit_ridership`
    - views `vw_laus_daily`, `vw_ridership_daily`

## 5. Temporal Architecture
### 5.1 Conformed Backbone
- `dim_date`: one row per calendar date.
- `dim_time`: one row per second (00:00:00–23:59:59).
- `dataset_asof`: dataset freshness + temporal coverage window.

### 5.2 GTFS Temporal Persistence
- `bridge_gtfs_service_date`
  - Expanded from `calendar.txt` + `calendar_dates.txt`.
- `fact_gtfs_stop_event`
  - Stop-event grain with:
    - `service_date`
    - normalized `arrival_time`/`departure_time`
    - `day_offset`
    - raw traceability fields (`arrival_time_raw`, `departure_time_raw`)
    - `timepoint`

### 5.3 Cross-Granularity Harmonization
- `laus_county` and `transit_ridership` store:
  - `period_start_date`
  - `period_end_date`
  - `grain`
- Daily compatibility views:
  - `vw_laus_daily`
  - `vw_ridership_daily`

## 6. Data Flow
1. Source files read from `Data/`.
2. `process_data.py` writes curated artifacts to `output/`.
3. `load_data.py` ingests curated artifacts into database tables.
4. Validation checks enforce temporal consistency and overlap policy.
5. Reports summarize model state and coverage.

## 7. Quality and Guardrails
- GTFS service-date resolution must succeed for trip mappings.
- GTFS HH>=24 normalization enforced (`day_offset`, normalized 24h times).
- Invalid GTFS time strings logged (`output/gtfs_bad_times.csv`).
- Road sentinel `1900-01-01` converted to `NULL` + `lifecycle_quality='sentinel'`.
- Roundabout null opening years flagged with `opening_year_quality='unknown'`.
- Coverage intersection validation checks `dataset_asof` windows before cross-domain usage.

## 8. Runtime Strategy
- **Fast path (used in this run)**:
  - Temporal migration.
  - Load dimensions + metadata + monthly/bridge tables.
  - Skip heavy `fact_gtfs_stop_event` DB load.
- **Full path**:
  - Execute full `process_data.py`.
  - Execute full `load_data.py` including `fact_gtfs_stop_event`.

## 9. Current Operational Status (as loaded in DB)
- Populated quickly:
  - `dim_date`, `dim_time`, `dataset_asof`
  - `laus_county`, `transit_ridership`
  - `bridge_gtfs_service_date`
- Deferred (long runtime):
  - `fact_gtfs_stop_event` load from `output/gtfs_stop_events.csv`

## 10. Recommended Full Production Run
1. Run `py -3 process_data.py` (full regeneration).
2. Run `py -3 load_data.py` (full load, including GTFS stop-event fact).
3. Resolve/acknowledge overlap policy outcome from `dataset_asof` before cross-domain dashboards.
