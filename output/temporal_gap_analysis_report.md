# Temporal Gap Analysis Report

Generated: 2026-02-21  
Project: `enterprise-data-solution`  
Scope: Temporal quality, temporal linkage, and temporal modeling gaps across raw data, processed outputs, and target schema.

## 1. Executive Summary

The current pipeline has a major temporal disconnect centered on GTFS `timepoint` values.

Key conclusion: `timepoint` exists at the stop-event level in raw GTFS (`Data/Transit Information/stop_times.txt:1`) but is dropped in the processed output because transit is materialized only as a static stops layer (`output/metro_transit_stops.shp`) with no date/time keys.

The most important temporal gaps are:

1. Stop-level schedule events are not persisted as date-connected facts.
2. GTFS service calendar logic is not expanded into service dates.
3. Cross-dataset time windows are mostly non-overlapping for 2026 GTFS analysis.
4. Time encoding and date quality issues are not normalized (`HH>=24`, sentinel dates like `1900-01-01`).
5. `schema.sql` lacks a conformed time model for operational and analytical joins.

## 2. Methodology

Analysis combined:

1. Raw data profiling from `Data/` (GTFS, weather, unemployment, ridership, census-like files).
2. Processed output profiling from `output/` shapefiles and report.
3. Pipeline review in `process_data.py`.
4. Schema review in `schema.sql`.

Primary evidence files:

1. `Data/Transit Information/stop_times.txt:1`
2. `Data/Transit Information/calendar.txt:1`
3. `Data/Transit Information/calendar_dates.txt:1`
4. `Data/Transit Information/feed_info.txt:1`
5. `Data/mn_ghcn_daily/US1MNAA0003.csv:1`
6. `process_data.py:356`
7. `process_data.py:749`
8. `process_data.py:778`
9. `output/data_modeling_report.txt:213`
10. `schema.sql:352`

## 3. Current Temporal Landscape

### 3.1 GTFS (Operational Transit Time)

1. Feed window (`feed_info`): 2026-02-14 to 2026-06-12.
2. Calendar-defined service window (`calendar`): 2026-02-14 to 2026-04-03.
3. Distinct expanded service dates: 49 days.
4. Trips: 35,037.
5. Stop times: 1,677,484 rows.
6. `timepoint=1`: 264,598 rows (15.77%).
7. Arrival time range: `02:32:00` to `26:34:00`.
8. Rows with arrival hour `>=24`: 32,252 (1.92%).
9. Expanded stop-event footprint (trip x stop x service_date): 15,712,669 rows.

Interpretation: the raw data supports detailed temporal analytics, but the processed model does not preserve it.

### 3.2 Weather (Daily)

1. Station files: 2,675.
2. Date range: 1877-08-05 to 2026-02-19.
3. Overlap with GTFS feed window: 6 days.

Interpretation: only a short overlapping segment exists for direct GTFS-vs-weather analysis in the current snapshot.

### 3.3 Labor and Ridership (Monthly/Annual)

1. LAUS periods: 14 distinct, from `Nov-24` to `Dec-25 p`.
2. Ridership monthly estimates: `9/2024` to `12/2025`.
3. Ridership annual columns: 2002 to 2025.
4. Overlap with GTFS feed window (2026-02-14 onward): 0 days for LAUS and monthly ridership.

Interpretation: strong temporal grain and coverage mismatch with 2026 GTFS operational data.

### 3.4 Processed Output Layers (`output/*.shp`)

Temporal columns present:

1. `metro_major_roads.shp`: `EFF_DATE`, `RET_DATE`, `EDIT_DATE`.
2. `mn_roundabouts.shp`: `YEAR_OPENE`.

Temporal columns absent:

1. `metro_transit_stops.shp` has no temporal columns.
2. `mn_counties.shp`, `mn_health_indicators.shp`, `mn_medians.shp`, `mn_smart_location.shp` have no temporal columns.

Quality note:

1. `metro_major_roads.shp`: `EFF_DATE=1900-01-01` appears in 36,770 rows.
2. `metro_major_roads.shp`: `RET_DATE=1900-01-01` appears in 30,399 rows.
3. `mn_roundabouts.shp`: `YEAR_OPENE` null in 89 of 583 rows.

Interpretation: temporal attributes exist in some layers but have sentinel/null quality issues and are not integrated into a conformed temporal model.

## 4. Gap Analysis (Ranked)

## Gap G1 (Critical): Disconnected GTFS `timepoint`

Evidence:

1. `timepoint` exists in `Data/Transit Information/stop_times.txt:1`.
2. `process_data.py` loads GTFS tables but writes only stop geometry (`process_data.py:356`).
3. Output transit layer has no date/time columns.

Impact:

1. Cannot analyze on-time or schedule checkpoint behavior by date/time.
2. Cannot join stop event timing to weather, disruptions, or simulation clocks.
3. Temporal claims in reporting are not physically realized in persisted output.

## Gap G2 (Critical): Missing service-date bridge (calendar expansion not materialized)

Evidence:

1. Calendar and exceptions exist (`calendar.txt`, `calendar_dates.txt`).
2. No persisted `service_date` bridge table in output or schema.

Impact:

1. No direct mapping from `trip_id`/`timepoint` to actual service dates.
2. Date-level metrics require repeated ad hoc expansion logic.

## Gap G3 (High): Cross-domain temporal coverage misalignment

Evidence:

1. GTFS feed starts 2026-02-14.
2. LAUS and monthly ridership end at 2025.
3. Overlap with GTFS for LAUS/ridership is zero.

Impact:

1. Cross-domain KPIs for 2026 transit operations versus economics/ridership are invalid or empty.
2. Time-based dashboards risk silent null joins.

## Gap G4 (High): Time normalization not handled (`HH>=24`)

Evidence:

1. 32,252 GTFS rows have arrival hour >=24.

Impact:

1. Naive parsing treats these as invalid or same-day times.
2. Day-boundary errors skew first/last trip metrics and daily aggregations.

## Gap G5 (Medium): Sentinel/default date contamination

Evidence:

1. Road dates frequently use `1900-01-01` as placeholder.

Impact:

1. False chronology in lifecycle analytics.
2. Misleading min/max date summaries and poor filtering behavior.

## Gap G6 (Medium): Schema lacks conformed temporal dimensions and valid-time fields

Evidence from `schema.sql`:

1. No `dim_date`, `dim_time`, or `dim_month` tables.
2. Limited temporal fields exist mainly in `simulation_results` (`schema.sql:352`) and `created_at` metadata columns.
3. Network/source tables do not track `valid_from`, `valid_to`, or `as_of_date`.

Impact:

1. Inconsistent temporal joins across facts and dimensions.
2. Difficult to support multi-grain analytics (event, day, month, year) consistently.

## Gap G7 (Medium): Report/model inconsistency

Evidence:

1. Report states temporal GTFS relational model is preserved (`output/data_modeling_report.txt:213`).
2. Persisted output does not include stop-time-level temporal relation.

Impact:

1. Governance risk and documentation drift.
2. Higher chance of downstream misinterpretation.

## 5. Root Cause Summary

Primary root causes:

1. Pipeline orientation is geospatial snapshot-first, not event-time-first.
2. GTFS temporal tables are read for reporting context, not persisted into fact tables.
3. Schema design prioritizes static spatial features and simulation outputs over conformed temporal modeling.
4. No enforced temporal QA layer for sentinel dates, partial coverage windows, or day-offset time parsing.

## 6. Target-State Requirements

The platform needs a temporal backbone with four capabilities:

1. Conformed dimensions.
2. Event-level transit facts.
3. Multi-grain harmonization.
4. Temporal quality controls.

Minimum target tables:

1. `dim_date(date_key, full_date, day_of_week, is_weekend, month_key, year, ...)`
2. `dim_time(time_key, hhmmss, second_of_day, is_over_24h_original, day_offset, ...)`
3. `dim_month(month_key, year, month, month_start_date, month_end_date, ...)`
4. `bridge_gtfs_service_date(service_id, service_date, source_feed_version)`
5. `fact_gtfs_stop_event(trip_id, stop_id, service_date, arrival_time_key, departure_time_key, timepoint, stop_sequence, source_feed_version, ...)`
6. `dataset_asof(dataset_name, as_of_date, coverage_start, coverage_end, load_timestamp, ...)`

## 7. Remediation Roadmap

## Phase 1: Temporal Foundation (Immediate)

1. Add conformed time/date/month dimensions to schema.
2. Add dataset coverage metadata table.
3. Define temporal standards:
   - Local transit timezone handling.
   - Rule for `HH>=24`.
   - Sentinel/null date policy.

## Phase 2: GTFS Temporal Materialization (Immediate)

1. Expand `calendar` + `calendar_dates` into service dates.
2. Build stop-event fact table from `stop_times + trips + service_dates`.
3. Preserve `timepoint` in fact rows.
4. Keep stops geometry as dimension linked by `stop_id`.

## Phase 3: Multi-Source Harmonization (Near Term)

1. Add `period_start_date`, `period_end_date`, and `grain` for LAUS/ridership/annual datasets.
2. Create compatibility views at common grains:
   - Daily operational.
   - Monthly planning.
   - Annual strategic.

## Phase 4: QA, Governance, and Reporting (Near Term)

1. Add temporal QA checks in pipeline.
2. Fail build on critical temporal integrity errors.
3. Update generated report to include:
   - Coverage windows by dataset.
   - Overlap matrix.
   - Sentinel/null date counts.
   - Event-row completeness metrics.

## 8. Acceptance Criteria

A corrected temporal model is acceptable when:

1. `timepoint` is queryable by `service_date` and `stop_id`.
2. No GTFS event row lacks a resolved `service_date`.
3. `HH>=24` times are normalized with explicit day offset.
4. Sentinel dates are either nullified or explicitly flagged and excluded from valid-time analytics.
5. Coverage mismatch warnings are produced for all cross-dataset joins.
6. Temporal claims in reports match persisted artifacts.

## 9. Priority Decision Matrix

Priority 1 (must fix now):

1. G1 Disconnected `timepoint`.
2. G2 Missing service-date bridge.
3. G4 Time normalization for `HH>=24`.

Priority 2 (next):

1. G3 Coverage harmonization strategy.
2. G6 Conformed temporal schema additions.

Priority 3 (stabilization):

1. G5 Sentinel date cleanup.
2. G7 Report/model consistency hardening.

## 10. Appendix: Quantitative Snapshot

GTFS:

1. Trips: 35,037.
2. Stop-times: 1,677,484.
3. Timepoint rows: 264,598 (15.77%).
4. `HH>=24` rows: 32,252 (1.92%).
5. Service dates (expanded): 49.
6. Expanded stop-event rows: 15,712,669.

Weather:

1. Station CSV files: 2,675.
2. Coverage: 1877-08-05 to 2026-02-19.

Monthly/Annual:

1. LAUS periods: Nov-24 to Dec-25 p.
2. Ridership monthly estimates: 9/2024 to 12/2025.
3. Ridership annual columns: 2002 to 2025.

GTFS feed overlap days:

1. Weather daily: 6.
2. LAUS monthly: 0.
3. Ridership monthly: 0.
4. ACS 2024: 0.
5. Decennial 2020: 0.
6. Roundabout year domain: 0.

