# Location Scope and Results Summary

Generated: 2026-02-21

## 1. Location Restriction (Direct Answer)

The project is primarily restricted to **Minnesota**, with a **Twin Cities metro subset** for transit and road-network operations.

- Minnesota statewide scope:
  - Counties (`mn_counties.shp`, 87 counties)
  - Health tracts (`mn_health_indicators.shp`, 1,500 tracts)
  - EPA Smart Location block groups (`mn_smart_location.shp`, 4,111 block groups)
  - Road structures (`mn_roundabouts.shp`, `mn_medians.shp`)
  - LAUS unemployment extraction (MN-only filter, `state_fips == 27`)
  - Weather station set (`Data/mn_ghcn_daily`) verified as MN-only (2,675/2,675 station files have `NAME` ending `, MN US`)

- Twin Cities metro scope:
  - Road centerlines summary/output labeled as Twin Cities 10-county metro coverage (`metro_major_roads.shp`)
  - Metro Transit GTFS stops/events (`metro_transit_stops.shp`, `gtfs_service_dates.csv`, `gtfs_stop_events.csv`)
  - Ridership filtered to UZA `Minneapolis--St. Paul, MN`

- Wider-than-MN sources present but not core MN modeling outputs:
  - Transitland dataset (US geography) is profiled as reference context.
  - BRFSS and some federal tabular datasets are broad/national sources, but core spatial outputs are MN-focused.

## 2. Summary of Current Results

Based on the latest generated artifacts in `output/`:

- Spatial outputs:
  - `mn_counties.shp`: 87 Minnesota counties
  - `mn_smart_location.shp`: 4,111 MN block groups
  - `mn_health_indicators.shp`: 1,500 MN tracts
  - `mn_roundabouts.shp`: 583 roundabouts
  - `mn_medians.shp`: 22,316 median features
  - `metro_transit_stops.shp`: 8,565 stops

- Temporal/operational outputs:
  - `gtfs_service_dates.csv`: 316 service-date rows
  - `gtfs_stop_events.csv`: 15,712,669 stop-event fact rows
  - `laus_county.csv`: 1,131 MN monthly rows
  - `transit_ridership.csv`: 2,963 monthly rows

- Coverage metadata (`output/dataset_asof.csv`):
  - GTFS: 2026-02-14 to 2026-04-03
  - LAUS: 2024-11-01 to 2025-11-30
  - transit_ridership: 2002-01-01 to 2025-12-31
  - weather_daily: 1877-08-05 to 2026-02-19
  - Cross-dataset overlap (GTFS + weather + LAUS + ridership): **NONE** (latest start 2026-02-14 > earliest end 2025-11-30)

## 3. Notes

- The processing log in `output/data_modeling_report.txt` records a road-centerline step error (`name 'date' is not defined`) during one run; verify road outputs were regenerated in a clean run before final production use.
