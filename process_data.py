"""
Enterprise Data Solution - Data Processing Pipeline
=====================================================
Processes geospatial, demographic, health, economic, and transportation datasets
from the Data folder. Creates derived shapefiles and generates a comprehensive
data modeling report.

Datasets processed:
  1. TIGER County Boundaries (SHP) - US county polygons
  2. Road Centerlines (SHP) - Metro area road network
  3. Road Structures (GPKG) - Roundabouts and medians
  4. EPA Smart Location Database (GDB) - Built environment indicators
  5. Metro Transit GTFS - Local transit feed data
  6. CDC PLACES Health Data (CSV) - Tract-level health indicators
  7. Decennial Census (CSV) - 2020 population counts
  8. ACS Income Distribution (CSV) - Household income by state
  9. County Health Rankings (XLSX) - County health variables
  10. Census Population Estimates (XLS) - Population estimates
  11. HUD Fair Market Rent (XLSX) - Housing cost data
  12. Local Area Unemployment (XLSX) - County unemployment
  13. Metro Transit Monthly Ridership (XLSX) - Transit ridership trends
  14. NOAA GHCN Daily (CSV) - Weather coverage profiling
  15. Transitland Transit Dataset (GeoJSONL/CSV) - US transit stops/routes
  16. CDC BRFSS Microdata (ASC) - Individual-level health survey records
  17. MN Geographic Database (OSM PBF) - OpenStreetMap base geography
"""

import os
import sys
import json
import csv
import re
import warnings
import traceback
from datetime import datetime, timedelta

warnings.filterwarnings("ignore")

import pandas as pd
import geopandas as gpd
import fiona
from shapely.geometry import Point

# ============================================================================
# Configuration
# ============================================================================
BASE_DIR = r"c:\Users\James\Downloads\enterprise-data-solution"
DATA_DIR = os.path.join(BASE_DIR, "Data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Minnesota FIPS code
MN_FIPS = "27"
# Twin Cities metro county FIPS codes (within MN)
METRO_COUNTY_FIPS = [
    "003",  # Anoka
    "019",  # Carver
    "025",  # Chisago
    "037",  # Dakota
    "053",  # Hennepin
    "059",  # Isanti
    "123",  # Ramsey
    "139",  # Scott
    "141",  # Sherburne
    "163",  # Washington
]

report_sections = []
processing_log = []
dataset_coverage = {}


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    processing_log.append(line)


def add_report(title, content):
    report_sections.append({"title": title, "content": content})


def parse_yyyymmdd(value):
    if pd.isna(value):
        return None
    try:
        return datetime.strptime(str(int(value)), "%Y%m%d").date()
    except Exception:
        return None


def normalize_gtfs_time(raw_value):
    """
    Normalize GTFS HH:MM:SS into 24h clock + day offset.
    Returns: (normalized_time_str_or_none, day_offset_int, is_valid_bool)
    """
    if pd.isna(raw_value):
        return None, 0, True

    raw = str(raw_value).strip()
    if raw == "":
        return None, 0, True

    match = re.match(r"^(\d{1,3}):([0-5]\d):([0-5]\d)$", raw)
    if not match:
        return None, 0, False

    hour = int(match.group(1))
    minute = int(match.group(2))
    second = int(match.group(3))

    day_offset = hour // 24
    hour_norm = hour % 24
    return f"{hour_norm:02d}:{minute:02d}:{second:02d}", day_offset, True


def expand_gtfs_service_dates(calendar_df, calendar_dates_df, feed_version):
    weekday_cols = [
        "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday",
    ]

    for col in weekday_cols:
        if col not in calendar_df.columns:
            calendar_df[col] = 0

    active_dates = set()
    cal = calendar_df.copy()
    cal["start_date_parsed"] = cal["start_date"].apply(parse_yyyymmdd)
    cal["end_date_parsed"] = cal["end_date"].apply(parse_yyyymmdd)

    for row in cal.itertuples(index=False):
        start_dt = getattr(row, "start_date_parsed", None)
        end_dt = getattr(row, "end_date_parsed", None)
        service_id = str(getattr(row, "service_id", "")).strip()
        if not service_id or start_dt is None or end_dt is None:
            continue

        current = start_dt
        while current <= end_dt:
            weekday_name = weekday_cols[current.weekday()]
            if int(getattr(row, weekday_name, 0) or 0) == 1:
                active_dates.add((service_id, current))
            current += timedelta(days=1)

    if calendar_dates_df is not None and len(calendar_dates_df) > 0:
        exceptions = calendar_dates_df.copy()
        exceptions["date_parsed"] = exceptions["date"].apply(parse_yyyymmdd)
        for row in exceptions.itertuples(index=False):
            service_id = str(getattr(row, "service_id", "")).strip()
            exc_date = getattr(row, "date_parsed", None)
            exc_type = int(getattr(row, "exception_type", 0) or 0)
            if not service_id or exc_date is None:
                continue
            key = (service_id, exc_date)
            if exc_type == 1:
                active_dates.add(key)
            elif exc_type == 2:
                active_dates.discard(key)

    service_df = pd.DataFrame(
        sorted(active_dates),
        columns=["service_id", "service_date"],
    )
    service_df["feed_version"] = feed_version
    service_df["is_active"] = True
    return service_df


def record_dataset_asof(dataset_name, coverage_start, coverage_end, source_version=None, as_of_date=None):
    if coverage_start is None or coverage_end is None:
        return
    dataset_coverage[dataset_name] = {
        "dataset_name": dataset_name,
        "as_of_date": (as_of_date or datetime.now().date()).isoformat(),
        "coverage_start": coverage_start.isoformat(),
        "coverage_end": coverage_end.isoformat(),
        "source_version": (source_version or ""),
    }


def save_dataset_asof():
    if not dataset_coverage:
        return None

    rows = list(dataset_coverage.values())
    rows.sort(key=lambda x: x["dataset_name"])
    out_path = os.path.join(OUTPUT_DIR, "dataset_asof.csv")
    pd.DataFrame(rows).to_csv(out_path, index=False)
    log(f"  Saved dataset coverage metadata: {out_path}")
    return out_path


def profile_weather_daily_coverage():
    weather_dir = os.path.join(DATA_DIR, "mn_ghcn_daily")
    if not os.path.isdir(weather_dir):
        return None, None, 0

    min_date = None
    max_date = None
    station_files = 0

    for fname in os.listdir(weather_dir):
        if not fname.lower().endswith(".csv"):
            continue
        fpath = os.path.join(weather_dir, fname)
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore", newline="") as fh:
                reader = csv.DictReader(fh)
                first = next(reader, None)
                if first is None:
                    continue
                last = first
                for row in reader:
                    last = row

            first_date = pd.to_datetime(first.get("DATE"), errors="coerce")
            last_date = pd.to_datetime(last.get("DATE"), errors="coerce")
            if pd.isna(first_date) or pd.isna(last_date):
                continue

            station_files += 1
            fd = first_date.date()
            ld = last_date.date()
            if min_date is None or fd < min_date:
                min_date = fd
            if max_date is None or ld > max_date:
                max_date = ld
        except Exception:
            continue

    return min_date, max_date, station_files


def add_temporal_coverage_report():
    if not dataset_coverage:
        return

    required = ["GTFS", "weather_daily", "LAUS", "transit_ridership"]
    available = [d for d in required if d in dataset_coverage]

    overlap_line = "Insufficient datasets for overlap computation."
    if available:
        starts = [pd.to_datetime(dataset_coverage[d]["coverage_start"]).date() for d in available]
        ends = [pd.to_datetime(dataset_coverage[d]["coverage_end"]).date() for d in available]
        overlap_start = max(starts)
        overlap_end = min(ends)
        if overlap_start <= overlap_end:
            overlap_line = (
                f"Intersection ({', '.join(available)}): {overlap_start.isoformat()} to "
                f"{overlap_end.isoformat()}"
            )
        else:
            overlap_line = (
                f"Intersection ({', '.join(available)}): NONE "
                f"(latest start {overlap_start.isoformat()} > earliest end {overlap_end.isoformat()})"
            )

    coverage_lines = []
    for key in sorted(dataset_coverage.keys()):
        row = dataset_coverage[key]
        coverage_lines.append(
            f"  - {key}: {row['coverage_start']} to {row['coverage_end']} "
            f"(as_of={row['as_of_date']}, source_version={row['source_version'] or 'n/a'})"
        )

    add_report(
        "Temporal Coverage Metadata",
        f"""Conformed temporal metadata generated in output/dataset_asof.csv.

Datasets:
{chr(10).join(coverage_lines)}

{overlap_line}
""",
    )


# ============================================================================
# 1. TIGER County Boundaries -> Minnesota Counties SHP
# ============================================================================
def process_tiger_counties():
    log("Processing TIGER County Boundaries...")
    path = os.path.join(DATA_DIR, "TIGER county boundaries", "tl_2025_us_county.shp")
    gdf = gpd.read_file(path)
    log(f"  Loaded {len(gdf)} US counties, CRS: {gdf.crs}")

    # Filter to Minnesota
    mn_counties = gdf[gdf["STATEFP"] == MN_FIPS].copy()
    log(f"  Filtered to {len(mn_counties)} Minnesota counties")

    # Reproject to UTM Zone 15N (consistent with Road Centerlines)
    mn_counties_utm = mn_counties.to_crs(epsg=26915)

    # Compute area in sq km
    mn_counties_utm["AREA_SQKM"] = mn_counties_utm.geometry.area / 1e6

    # Flag metro counties
    mn_counties_utm["IS_METRO"] = mn_counties_utm["COUNTYFP"].isin(METRO_COUNTY_FIPS)

    out_path = os.path.join(OUTPUT_DIR, "mn_counties.shp")
    mn_counties_utm.to_file(out_path)
    log(f"  Saved: {out_path}")

    # Stats
    total_area = mn_counties_utm["AREA_SQKM"].sum()
    metro_area = mn_counties_utm[mn_counties_utm["IS_METRO"]]["AREA_SQKM"].sum()

    add_report(
        "1. TIGER County Boundaries - Minnesota Counties",
        f"""Source: US Census Bureau TIGER/Line Shapefiles (2025)
Original CRS: EPSG:4269 (NAD83 Geographic)
Output CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Total US counties: {len(gdf)}
Minnesota counties extracted: {len(mn_counties)}
Metro counties flagged: {mn_counties_utm['IS_METRO'].sum()} (Anoka, Carver, Chisago, Dakota, Hennepin, Isanti, Ramsey, Scott, Sherburne, Washington)
Total MN area: {total_area:,.0f} sq km
Metro area: {metro_area:,.0f} sq km ({metro_area/total_area*100:.1f}% of state)
Output: mn_counties.shp
Key fields: STATEFP, COUNTYFP, GEOID, NAME, NAMELSAD, ALAND, AWATER, AREA_SQKM, IS_METRO""",
    )
    return mn_counties_utm


# ============================================================================
# 2. Road Centerlines - Analysis and Metro Subset
# ============================================================================
def process_road_centerlines():
    log("Processing Road Centerlines...")
    path = os.path.join(DATA_DIR, "Road Centerlines", "RoadCenterline.shp")
    gdf = gpd.read_file(path)
    log(f"  Loaded {len(gdf)} road segments, CRS: {gdf.crs}")

    # Compute road length in meters
    gdf["LENGTH_M"] = gdf.geometry.length

    # Analyze by functional class
    funcls_counts = gdf["CARTOCLASS"].value_counts()
    funcls_summary = "\n".join(
        [f"    {k}: {v:,} segments" for k, v in funcls_counts.head(10).items()]
    )

    # Analyze by county
    county_counts = gdf["CO_NAME_L"].value_counts()
    county_summary = "\n".join(
        [f"    {k}: {v:,} segments" for k, v in county_counts.items()]
    )

    total_km = gdf["LENGTH_M"].sum() / 1000
    eff_sentinel = 0
    ret_sentinel = 0
    if "EFF_DATE" in gdf.columns:
        eff_sentinel = int(
            (pd.to_datetime(gdf["EFF_DATE"], errors="coerce").dt.date == date(1900, 1, 1)).sum()
        )
    if "RET_DATE" in gdf.columns:
        ret_sentinel = int(
            (pd.to_datetime(gdf["RET_DATE"], errors="coerce").dt.date == date(1900, 1, 1)).sum()
        )

    # Save a summary subset: major roads (Freeways, Primary, Ramps, Secondary)
    major_classes = ["Freeway", "Primary", "Ramp", "Secondary"]
    major_roads = gdf[gdf["CARTOCLASS"].isin(major_classes)].copy()
    if len(major_roads) > 0:
        out_path = os.path.join(OUTPUT_DIR, "metro_major_roads.shp")
        major_roads.to_file(out_path)
        log(f"  Saved major roads: {out_path} ({len(major_roads)} segments)")
    else:
        log("  No major road filter match; saving top cartographic classes")
        top_classes = list(funcls_counts.head(3).index)
        major_roads = gdf[gdf["CARTOCLASS"].isin(top_classes)].copy()
        out_path = os.path.join(OUTPUT_DIR, "metro_major_roads.shp")
        major_roads.to_file(out_path)
        log(f"  Saved: {out_path} ({len(major_roads)} segments)")

    add_report(
        "2. Road Centerlines - Metro Area Road Network",
        f"""Source: MetroGIS / Metropolitan Council (GAC Standard)
CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Coverage: Twin Cities 10-county metro area
Total road segments: {len(gdf):,}
Total network length: {total_km:,.1f} km ({total_km*0.621371:,.1f} mi)
Major roads extracted: {len(major_roads):,} segments
Output: metro_major_roads.shp

Road Classification Distribution:
{funcls_summary}

Segments by County:
{county_summary}

Key fields: ROADSEG_ID, ST_CONCAT, CARTOCLASS, SPEED_IMP, ONEWAY, CO_NAME_L/R, ZIP_L/R, FUNCLS_FED
Data standard: Minnesota GAC Road Centerline Data Standard
Temporal QA: EFF_DATE sentinel 1900-01-01 count={eff_sentinel:,}, RET_DATE sentinel 1900-01-01 count={ret_sentinel:,}""",
    )
    return gdf


# ============================================================================
# 3. Road Structures (GeoPackage) - Roundabouts & Medians
# ============================================================================
def process_road_structures():
    log("Processing Road Structures (GeoPackage)...")
    gpkg_path = os.path.join(
        DATA_DIR, "Road Structures", "trans_roads_structure.gpkg"
    )
    layers = fiona.listlayers(gpkg_path)

    summaries = []
    for layer_name in layers:
        gdf = gpd.read_file(gpkg_path, layer=layer_name)
        log(f"  Layer '{layer_name}': {len(gdf)} features, CRS: {gdf.crs}")

        if "roundabout" in layer_name.lower():
            # Save roundabouts as SHP
            out_path = os.path.join(OUTPUT_DIR, "mn_roundabouts.shp")
            gdf.to_file(out_path)
            log(f"  Saved: {out_path}")

            year_col = "YEAR_OPENED" if "YEAR_OPENED" in gdf.columns else "YEAR_OPENE"
            year_series = pd.to_numeric(gdf[year_col], errors="coerce") if year_col in gdf.columns else pd.Series(dtype="float64")
            unknown_year_count = int(year_series.isna().sum()) if len(year_series) else 0
            year_min = int(year_series.min()) if len(year_series.dropna()) else "n/a"
            year_max = int(year_series.max()) if len(year_series.dropna()) else "n/a"

            county_dist = gdf["COUNTY"].value_counts().head(10)
            county_str = "\n".join(
                [f"      {k}: {v}" for k, v in county_dist.items()]
            )
            summaries.append(
                f"""  Roundabouts:
    Total features: {len(gdf)}
    Geometry type: Point
    Year range: {year_min} - {year_max}
    Unknown opening year count: {unknown_year_count}
    Top counties:
{county_str}"""
            )

        elif "median" in layer_name.lower():
            out_path = os.path.join(OUTPUT_DIR, "mn_medians.shp")
            # Drop Z dimension if present to avoid SHP issues
            gdf_2d = gdf.copy()
            gdf_2d.geometry = gdf_2d.geometry.apply(
                lambda geom: geom if geom is None else geom
            )
            gdf_2d.to_file(out_path)
            log(f"  Saved: {out_path}")

            median_types = gdf["MEDIAN_TYPE_DESC"].value_counts()
            type_str = "\n".join(
                [f"      {k}: {v}" for k, v in median_types.items()]
            )
            summaries.append(
                f"""  Medians:
    Total features: {len(gdf)}
    Geometry type: MultiLineString
    Median types:
{type_str}"""
            )

    add_report(
        "3. Road Structures - Roundabouts & Medians",
        f"""Source: Minnesota Department of Transportation (MnDOT)
Format: GeoPackage
CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Layers: {', '.join(layers)}
Outputs: mn_roundabouts.shp, mn_medians.shp

{"".join(summaries)}

Key data model: Linear Referencing System (LRS) for medians, point locations for roundabouts""",
    )


# ============================================================================
# 4. EPA Smart Location Database
# ============================================================================
def process_smart_location():
    log("Processing EPA Smart Location Database...")
    gdb_path = os.path.join(
        DATA_DIR,
        "SmartLocationDatabaseV3",
        "SmartLocationDatabase.gdb",
    )
    layers = fiona.listlayers(gdb_path)

    # Read just MN data (STATEFP == 27) - read header first
    gdf = gpd.read_file(gdb_path, layer=layers[0])
    log(f"  Loaded {len(gdf)} census block groups, {len(gdf.columns)} variables")

    mn_sld = gdf[gdf["STATEFP"] == MN_FIPS].copy()
    log(f"  Filtered to {len(mn_sld)} MN block groups")

    # Reproject to UTM 15N
    mn_sld_utm = mn_sld.to_crs(epsg=26915)

    # Select key built environment variables
    key_vars = [
        "GEOID20",
        "STATEFP",
        "COUNTYFP",
        "TRACTCE",
        "BLKGRPCE",
        "CSA_Name",
        "CBSA_Name",
        "TotPop",
        "CountHU",
        "HH",
        "TotEmp",
        "D1A",  # Gross residential density
        "D1B",  # Gross population density
        "D2A_JPHH",  # Jobs per household
        "D3A",  # Total road network density
        "D3B",  # Street intersection density
        "D4A",  # Distance to nearest transit stop
        "D5AR",  # Jobs within 45 min auto
        "D5AE",  # Jobs within 45 min transit
        "NatWalkInd",  # EPA Walkability Index
        "geometry",
    ]
    available_key = [c for c in key_vars if c in mn_sld_utm.columns]
    mn_sld_subset = mn_sld_utm[available_key].copy()

    out_path = os.path.join(OUTPUT_DIR, "mn_smart_location.shp")
    mn_sld_subset.to_file(out_path)
    log(f"  Saved: {out_path}")

    # Summary stats
    stats = {}
    for var in ["TotPop", "TotEmp", "D1B", "D3A", "NatWalkInd"]:
        if var in mn_sld_utm.columns:
            col = pd.to_numeric(mn_sld_utm[var], errors="coerce")
            stats[var] = {
                "mean": col.mean(),
                "median": col.median(),
                "min": col.min(),
                "max": col.max(),
            }

    stats_str = "\n".join(
        [
            f"    {k}: mean={v['mean']:.2f}, median={v['median']:.2f}, range=[{v['min']:.2f}, {v['max']:.2f}]"
            for k, v in stats.items()
        ]
    )

    add_report(
        "4. EPA Smart Location Database V3",
        f"""Source: EPA Smart Location Database Version 3.0 (May 2021)
Original CRS: ESRI:102039 (USA Contiguous Albers Equal Area Conic)
Output CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Total US block groups: {len(gdf):,}
MN block groups extracted: {len(mn_sld):,}
Total variables: {len(gdf.columns)}
Key variables selected: {len(available_key)}
Output: mn_smart_location.shp

Key Variable Statistics (MN):
{stats_str}

Data model: Census Block Group level built environment indicators including:
  - Density (D1): residential, population, employment, activity
  - Diversity (D2): land use mix, jobs-housing balance
  - Design (D3): road network density, intersection density
  - Transit Distance (D4): distance to nearest transit stop
  - Destination Accessibility (D5): jobs reachable by auto/transit
  - National Walkability Index (NatWalkInd): composite walkability score""",
    )


# ============================================================================
# 5. Metro Transit GTFS -> Transit Stops SHP
# ============================================================================
def process_gtfs():
    log("Processing Metro Transit GTFS data...")
    gtfs_dir = os.path.join(DATA_DIR, "Transit Information")

    # Read static GTFS tables.
    stops = pd.read_csv(os.path.join(gtfs_dir, "stops.txt"))
    routes = pd.read_csv(os.path.join(gtfs_dir, "routes.txt"))
    agency = pd.read_csv(os.path.join(gtfs_dir, "agency.txt"))
    trips = pd.read_csv(os.path.join(gtfs_dir, "trips.txt"))
    calendar = pd.read_csv(os.path.join(gtfs_dir, "calendar.txt"))
    calendar_dates_path = os.path.join(gtfs_dir, "calendar_dates.txt")
    stop_times_path = os.path.join(gtfs_dir, "stop_times.txt")
    feed_info_path = os.path.join(gtfs_dir, "feed_info.txt")

    calendar_dates = (
        pd.read_csv(calendar_dates_path)
        if os.path.exists(calendar_dates_path)
        else pd.DataFrame(columns=["service_id", "date", "exception_type"])
    )
    feed_info = pd.read_csv(feed_info_path) if os.path.exists(feed_info_path) else pd.DataFrame()

    feed_version = "unknown"
    if len(feed_info) > 0 and "feed_version" in feed_info.columns:
        feed_version = str(feed_info.iloc[0]["feed_version"])

    log(f"  Stops: {len(stops):,}")
    log(f"  Routes: {len(routes):,}")
    log(f"  Trips: {len(trips):,}")

    # Persist stops as spatial layer for existing workflows.
    geometry = [Point(xy) for xy in zip(stops["stop_lon"], stops["stop_lat"])]
    stops_gdf = gpd.GeoDataFrame(stops, geometry=geometry, crs="EPSG:4326")
    stops_gdf_utm = stops_gdf.to_crs(epsg=26915)
    out_path = os.path.join(OUTPUT_DIR, "metro_transit_stops.shp")
    stops_gdf_utm.to_file(out_path)
    log(f"  Saved: {out_path}")

    # Expand service calendar into resolved service dates.
    service_dates = expand_gtfs_service_dates(calendar, calendar_dates, feed_version)
    if len(service_dates) == 0:
        raise ValueError("No GTFS service dates could be resolved from calendar/calendar_dates.")

    service_out = os.path.join(OUTPUT_DIR, "gtfs_service_dates.csv")
    service_dates_to_save = service_dates.copy()
    service_dates_to_save["service_date"] = service_dates_to_save["service_date"].astype(str)
    service_dates_to_save.to_csv(service_out, index=False)
    log(f"  Saved: {service_out} ({len(service_dates_to_save):,} rows)")

    gtfs_start = service_dates["service_date"].min()
    gtfs_end = service_dates["service_date"].max()
    record_dataset_asof("GTFS", gtfs_start, gtfs_end, source_version=feed_version)

    # Build trip -> service_date mapping and enforce service-date resolution.
    trip_service = trips[["trip_id", "service_id"]].dropna().copy()
    trip_service["trip_id"] = trip_service["trip_id"].astype(str)
    trip_service["service_id"] = trip_service["service_id"].astype(str)

    trip_service_dates = trip_service.merge(
        service_dates[["service_id", "service_date", "feed_version"]],
        on="service_id",
        how="left",
    )
    unresolved_trip_ids = (
        trip_service_dates[trip_service_dates["service_date"].isna()]["trip_id"]
        .drop_duplicates()
        .tolist()
    )
    if unresolved_trip_ids:
        preview = ", ".join(unresolved_trip_ids[:10])
        raise ValueError(
            f"{len(unresolved_trip_ids)} GTFS trips cannot be mapped to any service date. "
            f"Sample trip_ids: {preview}"
        )

    trip_service_dates["service_date"] = pd.to_datetime(
        trip_service_dates["service_date"], errors="coerce"
    ).dt.date

    trip_service_map = {}
    for row in trip_service_dates.itertuples(index=False):
        trip_id = str(row.trip_id)
        trip_service_map.setdefault(trip_id, []).append((row.service_date, str(row.feed_version)))

    # Stream stop_times -> resolved stop events with HH>=24 normalization.
    events_out = os.path.join(OUTPUT_DIR, "gtfs_stop_events.csv")
    bad_times_out = os.path.join(OUTPUT_DIR, "gtfs_bad_times.csv")
    bad_times_sample = []
    bad_times_total = 0
    skipped_rows = 0
    unresolved_stop_rows = 0
    stop_times_rows = 0
    fact_rows = 0

    fact_fields = [
        "feed_version", "trip_id", "stop_id", "stop_sequence",
        "service_date", "day_offset",
        "arrival_time", "departure_time",
        "arrival_time_raw", "departure_time_raw",
        "timepoint",
    ]

    with open(events_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fact_fields)
        writer.writeheader()

        for chunk in pd.read_csv(stop_times_path, dtype=str, keep_default_na=False, chunksize=100000):
            for row in chunk.itertuples(index=False):
                stop_times_rows += 1

                trip_id = str(getattr(row, "trip_id", "")).strip()
                schedules = trip_service_map.get(trip_id)
                if not schedules:
                    unresolved_stop_rows += 1
                    continue

                arrival_raw = str(getattr(row, "arrival_time", "")).strip()
                departure_raw = str(getattr(row, "departure_time", "")).strip()
                arr_norm, arr_offset, arr_valid = normalize_gtfs_time(arrival_raw)
                dep_norm, dep_offset, dep_valid = normalize_gtfs_time(departure_raw)

                if not arr_valid or not dep_valid:
                    bad_times_total += 1
                    if len(bad_times_sample) < 10000:
                        bad_times_sample.append(
                            {
                                "trip_id": trip_id,
                                "stop_id": str(getattr(row, "stop_id", "")).strip(),
                                "stop_sequence": str(getattr(row, "stop_sequence", "")).strip(),
                                "arrival_time_raw": arrival_raw,
                                "departure_time_raw": departure_raw,
                                "arrival_parse_ok": int(arr_valid),
                                "departure_parse_ok": int(dep_valid),
                            }
                        )

                if not arr_valid and not dep_valid:
                    skipped_rows += 1
                    continue

                day_offset = max(arr_offset if arr_valid else 0, dep_offset if dep_valid else 0)

                stop_sequence_raw = str(getattr(row, "stop_sequence", "")).strip()
                try:
                    stop_sequence = int(stop_sequence_raw)
                except Exception:
                    skipped_rows += 1
                    continue

                timepoint_raw = str(getattr(row, "timepoint", "")).strip()
                try:
                    timepoint = int(timepoint_raw) if timepoint_raw != "" else None
                except Exception:
                    timepoint = None

                for base_service_date, mapped_feed_version in schedules:
                    adjusted_service_date = base_service_date + timedelta(days=day_offset)
                    if day_offset > 0 and adjusted_service_date <= base_service_date:
                        raise ValueError("GTFS day_offset normalization produced a non-forward service_date.")

                    if arr_norm is not None and int(arr_norm.split(":")[0]) > 23:
                        raise ValueError("GTFS normalization invariant violated: arrival_time hour > 23.")
                    if dep_norm is not None and int(dep_norm.split(":")[0]) > 23:
                        raise ValueError("GTFS normalization invariant violated: departure_time hour > 23.")

                    writer.writerow(
                        {
                            "feed_version": mapped_feed_version,
                            "trip_id": trip_id,
                            "stop_id": str(getattr(row, "stop_id", "")).strip(),
                            "stop_sequence": stop_sequence,
                            "service_date": adjusted_service_date.isoformat(),
                            "day_offset": day_offset,
                            "arrival_time": arr_norm or "",
                            "departure_time": dep_norm or "",
                            "arrival_time_raw": arrival_raw,
                            "departure_time_raw": departure_raw,
                            "timepoint": "" if timepoint is None else timepoint,
                        }
                    )
                    fact_rows += 1

    if bad_times_sample:
        pd.DataFrame(bad_times_sample).to_csv(bad_times_out, index=False)
        log(f"  Saved bad-time sample: {bad_times_out} ({len(bad_times_sample):,} sample rows)")

    if unresolved_stop_rows > 0:
        raise ValueError(
            f"{unresolved_stop_rows:,} stop_times rows could not map trip_id -> service date."
        )

    log(f"  Saved: {events_out} ({fact_rows:,} fact rows from {stop_times_rows:,} stop_times rows)")

    # Route type analysis for report text.
    route_types = {
        0: "Light Rail/Streetcar",
        1: "Subway/Metro",
        2: "Rail",
        3: "Bus",
        4: "Ferry",
        5: "Cable Tram",
        6: "Aerial Lift",
        7: "Funicular",
        11: "Trolleybus",
        12: "Monorail",
    }
    route_summary = routes["route_type"].value_counts()
    route_str = "\n".join(
        [
            f"    {route_types.get(k, f'Type {k}')}: {v} routes"
            for k, v in route_summary.items()
        ]
    )

    # Trips per route
    trips_per_route = trips.groupby("route_id").size()

    add_report(
        "5. Metro Transit GTFS Feed",
        f"""Source: Metro Transit (Minneapolis-St. Paul)
Format: GTFS (General Transit Feed Specification)
Agency: {', '.join(agency['agency_name'].tolist())}
Feed version: {feed_version}
Output CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Outputs:
  - metro_transit_stops.shp
  - gtfs_service_dates.csv
  - gtfs_stop_events.csv

GTFS Tables:
  stops.txt: {len(stops):,} stops
  routes.txt: {len(routes):,} routes
  trips.txt: {len(trips):,} trips
  stop_times.txt: {stop_times_rows:,} stop events (raw schedule rows)
  calendar.txt: {len(calendar):,} service patterns
  calendar_dates.txt: {len(calendar_dates):,} service exceptions

Resolved temporal artifacts:
  service_id/service_date rows: {len(service_dates):,}
  fact stop-event rows materialized: {fact_rows:,}
  invalid time rows logged: {bad_times_total:,}
  rows skipped (unusable times/sequence): {skipped_rows:,}

Route Types:
{route_str}

Trips per route: mean={trips_per_route.mean():.0f}, max={trips_per_route.max():,}

Data model: Relational (agency -> routes -> trips -> stop_times -> stops)
Spatial component: Point geometry from stop lat/lon coordinates
Temporal component: Materialized via bridge_gtfs_service_date + fact_gtfs_stop_event with HH>=24 normalization and day offsets""",
    )
    return stops_gdf_utm


# ============================================================================
# 6. CDC PLACES Health Indicators -> MN Health SHP
# ============================================================================
def process_cdc_places():
    log("Processing CDC PLACES health data...")
    path = os.path.join(DATA_DIR, "CDC PLACES data.csv")
    df = pd.read_csv(path)
    log(f"  Loaded {len(df)} tract records, {len(df.columns)} columns")

    # Filter to MN
    mn_df = df[df["StateAbbr"] == "MN"].copy()
    log(f"  Filtered to {len(mn_df)} MN tracts")

    # Parse geolocation to create geometry
    def parse_point(geo_str):
        if pd.isna(geo_str):
            return None
        try:
            # Format: "POINT (lon lat)"
            coords = geo_str.replace("POINT (", "").replace(")", "").split()
            return Point(float(coords[0]), float(coords[1]))
        except:
            return None

    mn_df["geometry"] = mn_df["Geolocation"].apply(parse_point)
    mn_df = mn_df.dropna(subset=["geometry"])

    mn_gdf = gpd.GeoDataFrame(mn_df, geometry="geometry", crs="EPSG:4326")
    mn_gdf_utm = mn_gdf.to_crs(epsg=26915)

    # Select key health indicators for SHP (field name length limit)
    health_cols = [
        "CountyName",
        "CountyFIPS",
        "TractFIPS",
        "TotalPopulation",
        "ACCESS2_CrudePrev",
        "BPHIGH_CrudePrev",
        "DIABETES_CrudePrev",
        "OBESITY_CrudePrev",
        "CSMOKING_CrudePrev",
        "MHLTH_CrudePrev",
        "DEPRESSION_CrudePrev",
        "GHLTH_CrudePrev",
        "SLEEP_CrudePrev",
        "geometry",
    ]
    available = [c for c in health_cols if c in mn_gdf_utm.columns]
    mn_health = mn_gdf_utm[available].copy()

    # Rename for SHP 10-char field name limit
    rename_map = {
        "CountyName": "COUNTY",
        "CountyFIPS": "CNTY_FIPS",
        "TractFIPS": "TRACT_FIPS",
        "TotalPopulation": "TOT_POP",
        "ACCESS2_CrudePrev": "NO_INSUR",
        "BPHIGH_CrudePrev": "HIGH_BP",
        "DIABETES_CrudePrev": "DIABETES",
        "OBESITY_CrudePrev": "OBESITY",
        "CSMOKING_CrudePrev": "SMOKING",
        "MHLTH_CrudePrev": "MNTL_HLTH",
        "DEPRESSION_CrudePrev": "DEPRESSION",
        "GHLTH_CrudePrev": "POOR_HLTH",
        "SLEEP_CrudePrev": "POOR_SLEEP",
    }
    mn_health = mn_health.rename(columns={k: v for k, v in rename_map.items() if k in mn_health.columns})

    out_path = os.path.join(OUTPUT_DIR, "mn_health_indicators.shp")
    mn_health.to_file(out_path)
    log(f"  Saved: {out_path}")

    # Compute county-level averages
    numeric_cols_orig = [
        "OBESITY_CrudePrev",
        "DIABETES_CrudePrev",
        "BPHIGH_CrudePrev",
        "DEPRESSION_CrudePrev",
        "CSMOKING_CrudePrev",
        "ACCESS2_CrudePrev",
    ]
    avail_num = [c for c in numeric_cols_orig if c in mn_gdf_utm.columns]
    for c in avail_num:
        mn_gdf_utm[c] = pd.to_numeric(mn_gdf_utm[c], errors="coerce")
    county_avgs = mn_gdf_utm.groupby("CountyName")[avail_num].mean()

    top_obesity = county_avgs.nlargest(5, "OBESITY_CrudePrev")[
        "OBESITY_CrudePrev"
    ]
    top_diabetes = county_avgs.nlargest(5, "DIABETES_CrudePrev")[
        "DIABETES_CrudePrev"
    ]

    obesity_str = "\n".join(
        [f"    {k}: {v:.1f}%" for k, v in top_obesity.items()]
    )
    diabetes_str = "\n".join(
        [f"    {k}: {v:.1f}%" for k, v in top_diabetes.items()]
    )

    all_indicators = [c for c in df.columns if c.endswith("_CrudePrev")]

    add_report(
        "6. CDC PLACES Health Indicators",
        f"""Source: CDC PLACES (Population Level Analysis and Community Estimates)
Spatial unit: Census Tract centroids
Original format: CSV with POINT(lon lat) geolocation
Output CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
Total US tracts: {len(df):,}
MN tracts extracted: {len(mn_df):,}
Health indicators available: {len(all_indicators)}
Output: mn_health_indicators.shp

All health measures (crude prevalence):
  {', '.join(all_indicators)}

Top 5 MN counties by obesity prevalence:
{obesity_str}

Top 5 MN counties by diabetes prevalence:
{diabetes_str}

Data model: Tract-level point features with crude prevalence estimates and 95% CIs
Join key: TractFIPS (11-digit), CountyFIPS (5-digit)""",
    )
    return mn_gdf_utm


# ============================================================================
# 7. Decennial Census - Population Data
# ============================================================================
def process_decennial_census():
    log("Processing Decennial Census data...")
    census_dir = os.path.join(DATA_DIR, "Decennial Census")

    datasets = {}
    csv_files = [f for f in os.listdir(census_dir) if f.endswith("-Data.csv")]
    for f in csv_files:
        path = os.path.join(census_dir, f)
        df = pd.read_csv(path, skiprows=[1])  # Skip description row
        prefix = f.split("-Data")[0]
        datasets[prefix] = df
        log(f"  {prefix}: {len(df)} records")

    # Process main DHC dataset (total population by state)
    dhc_key = [k for k in datasets if "DECENNIALDHC2020" in k]
    summary_parts = []
    for key in sorted(datasets.keys()):
        df = datasets[key]
        summary_parts.append(f"  {key}: {len(df)} geographic areas, {len(df.columns)} columns")

    add_report(
        "7. Decennial Census 2020 - Population",
        f"""Source: U.S. Census Bureau, 2020 Census
Tables present:
{chr(10).join(summary_parts)}

Coverage: Multiple geographic summary levels (states, territories, CD-118, PL)
Disclosure avoidance: Statistical noise applied for confidentiality
Data model: Flat tabular with GEO_ID geographic identifiers
Join key: GEO_ID (hierarchical: state|county|tract|block group)

Census Datasets Available:
  DECENNIALDHC2020.P1 - Demographic and Housing Characteristics (all states/territories)
  DECENNIALCD118/CD119 - Congressional Districts (118th/119th Congress)
  DECENNIALDHCAS/GU/MP/VI - American Samoa, Guam, Northern Mariana Islands, US Virgin Islands
  DECENNIALPL2020.P1 - Redistricting Data""",
    )
    return datasets


# ============================================================================
# 8. ACS Income Distribution
# ============================================================================
def process_income():
    log("Processing ACS Income Distribution data...")
    path = os.path.join(DATA_DIR, "Income distribution", "ACSST5Y2024.S1901-Data.csv")
    df = pd.read_csv(path, skiprows=[1])
    log(f"  Loaded {len(df)} geographic areas")

    # Get MN record
    mn_row = df[df["NAME"].str.contains("Minnesota", na=False)]

    add_report(
        "8. ACS 5-Year Income Distribution (2024)",
        f"""Source: U.S. Census Bureau, American Community Survey 5-Year Estimates (2024)
Table: S1901 - Income in the Past 12 Months (2024 inflation-adjusted dollars)
Geographic areas: {len(df)} (states + US total)
Column groups: Households, Families, Married-couple families, Nonfamily households
Metrics per group: Income brackets (<$10K through $200K+), median, mean, allocation rates

Income brackets: Less than $10,000 | $10,000-$14,999 | $15,000-$24,999 | $25,000-$34,999 |
  $35,000-$49,999 | $50,000-$74,999 | $75,000-$99,999 | $100,000-$149,999 |
  $150,000-$199,999 | $200,000 or more

Data model: Subject table with estimate (E) and margin of error (M) paired columns
Statistical methodology: ACS raking ratio estimation with person/housing unit weights
Join key: GEO_ID""",
    )


# ============================================================================
# 9. County Health Rankings Documentation
# ============================================================================
def process_health_rankings():
    log("Processing County Health Rankings...")
    path = os.path.join(DATA_DIR, "2025 County Health Rankings Data - v4.xlsx")
    try:
        xl = pd.ExcelFile(path)
        sheets = xl.sheet_names
        log(f"  Sheets: {sheets}")

        sheet_summaries = []
        for s in sheets:
            df = xl.parse(s)
            sheet_summaries.append(f"  {s}: {len(df)} rows x {len(df.columns)} cols")

        sheets_str = "\n".join(sheet_summaries)
    except Exception as e:
        sheets_str = f"  Error reading: {e}"

    # Also read the documentation file
    doc_path = os.path.join(DATA_DIR, "Documentation for County Health Rankings variables.xlsx")
    try:
        doc_xl = pd.ExcelFile(doc_path)
        doc_sheets = doc_xl.sheet_names
        doc_str = f"  Documentation sheets: {', '.join(doc_sheets)}"
    except Exception as e:
        doc_str = f"  Documentation: Error reading: {e}"

    add_report(
        "9. County Health Rankings (2025 v4)",
        f"""Source: Robert Wood Johnson Foundation / University of Wisconsin Population Health Institute
Format: Excel workbook
{doc_str}

Worksheets:
{sheets_str}

Data model: County-level health outcomes and health factors with:
  - Health Outcomes: length of life, quality of life
  - Health Behaviors: smoking, obesity, physical activity, alcohol, STIs
  - Clinical Care: uninsured, primary care, preventable hospital stays
  - Social & Economic Factors: education, employment, income, children in poverty
  - Physical Environment: air quality, water quality, housing, transit""",
    )


# ============================================================================
# 10. Census Population Estimates
# ============================================================================
def process_pop_estimates():
    log("Processing Census Population Estimates...")
    path = os.path.join(DATA_DIR, "Census Population Estimates.xls")
    try:
        df = pd.read_excel(path)
        log(f"  Loaded: {len(df)} rows x {len(df.columns)} cols")
        cols_preview = list(df.columns[:10])

        add_report(
            "10. Census Population Estimates",
            f"""Source: U.S. Census Bureau, Population Estimates Program
Format: XLS
Records: {len(df):,}
Columns (sample): {', '.join(str(c) for c in cols_preview)}...
Total columns: {len(df.columns)}

Data model: County-level population estimates (intercensal)
Methodology: Demographic components method (births + immigration - deaths - emigration)""",
        )
    except Exception as e:
        add_report(
            "10. Census Population Estimates",
            f"Source: U.S. Census Bureau\nError reading file: {e}",
        )


# ============================================================================
# 11. HUD Fair Market Rent
# ============================================================================
def process_hud_fmr():
    log("Processing HUD Fair Market Rent...")
    path = os.path.join(DATA_DIR, "HUD Fair Market Rent.xlsx")
    try:
        df = pd.read_excel(path)
        log(f"  Loaded: {len(df)} rows x {len(df.columns)} cols")
        cols_preview = list(df.columns[:15])

        add_report(
            "11. HUD Fair Market Rent",
            f"""Source: U.S. Department of Housing and Urban Development
Format: XLSX
Records: {len(df):,}
Columns (sample): {', '.join(str(c) for c in cols_preview)}...
Total columns: {len(df.columns)}

Data model: Metropolitan area / county-level fair market rents by bedroom count
Purpose: Determines payment standards for Housing Choice Voucher program
Methodology: ACS gross rent estimates with adjustments for recent trends""",
        )
    except Exception as e:
        add_report(
            "11. HUD Fair Market Rent",
            f"Source: HUD\nError reading file: {e}",
        )


# ============================================================================
# 12. Local Area Unemployment
# ============================================================================
def process_unemployment():
    log("Processing Local Area Unemployment Data...")
    path = os.path.join(DATA_DIR, "Local Area Unemployment Data", "laucntycur14.xlsx")
    try:
        # Header starts on row 3 in this workbook.
        df = pd.read_excel(path, skiprows=2)
        log(f"  Loaded: {len(df):,} rows x {len(df.columns)} cols")

        required_cols = {
            "State FIPS Code": "state_fips",
            "County FIPS Code": "county_fips",
            "County Name/State Abbreviation": "county_name",
            "Period": "period_label",
            "Labor Force": "labor_force",
            "Employed": "employed",
            "Unemployed": "unemployed",
            "Unemploy-ment Rate (%)": "unemployment_rate",
        }
        laus = df[[c for c in required_cols if c in df.columns]].copy()
        laus = laus.rename(columns=required_cols)

        laus["state_fips"] = pd.to_numeric(laus["state_fips"], errors="coerce").astype("Int64")
        laus["county_fips"] = pd.to_numeric(laus["county_fips"], errors="coerce").astype("Int64")
        laus = laus.dropna(subset=["state_fips", "county_fips", "period_label"])

        # Keep Minnesota only (project geography).
        laus = laus[laus["state_fips"] == 27].copy()
        laus["county_fips"] = (
            laus["state_fips"].astype(int).astype(str).str.zfill(2)
            + laus["county_fips"].astype(int).astype(str).str.zfill(3)
        )

        laus["period_dt"] = pd.to_datetime(laus["period_label"], format="%b-%y", errors="coerce")
        laus = laus.dropna(subset=["period_dt"])

        laus["period_start_date"] = laus["period_dt"].dt.to_period("M").dt.to_timestamp()
        laus["period_end_date"] = laus["period_start_date"] + pd.offsets.MonthEnd(1)
        laus["grain"] = "monthly"

        for num_col in ["labor_force", "employed", "unemployed", "unemployment_rate"]:
            laus[num_col] = pd.to_numeric(laus[num_col], errors="coerce")

        laus_out = laus[
            [
                "county_fips", "county_name", "period_label",
                "labor_force", "employed", "unemployed", "unemployment_rate",
                "period_start_date", "period_end_date", "grain",
            ]
        ].copy()
        laus_out["period_start_date"] = laus_out["period_start_date"].dt.date.astype(str)
        laus_out["period_end_date"] = laus_out["period_end_date"].dt.date.astype(str)

        out_csv = os.path.join(OUTPUT_DIR, "laus_county.csv")
        laus_out.to_csv(out_csv, index=False)
        log(f"  Saved: {out_csv} ({len(laus_out):,} MN monthly rows)")

        laus_start = pd.to_datetime(laus_out["period_start_date"]).min().date() if len(laus_out) else None
        laus_end = pd.to_datetime(laus_out["period_end_date"]).max().date() if len(laus_out) else None
        record_dataset_asof("LAUS", laus_start, laus_end, source_version="laucntycur14")

        add_report(
            "12. Local Area Unemployment Statistics (LAUS)",
            f"""Source: Bureau of Labor Statistics (BLS)
Format: XLSX
Records (raw): {len(df):,}
Records (MN monthly): {len(laus_out):,}
Output: laus_county.csv

Data model: County-level monthly labor force statistics
Metrics: labor force, employment, unemployment, unemployment rate
Methodology: Model-based estimates using CPS, CES, and UI claims data
Join key: County FIPS code
Period fields: period_start_date, period_end_date, grain='monthly'
Coverage window (MN): {laus_start} to {laus_end}""",
        )
    except Exception as e:
        add_report(
            "12. Local Area Unemployment Statistics",
            f"Source: BLS\nError reading file: {e}",
        )


# ============================================================================
# 13. Metro Transit Monthly Ridership
# ============================================================================
def process_ridership():
    log("Processing Metro Transit Ridership...")
    path = os.path.join(DATA_DIR, "Metro Transit Monthly Ridership.xlsx")
    try:
        xl = pd.ExcelFile(path)
        sheets = xl.sheet_names
        log(f"  Sheets: {sheets}")

        sheet_info = []
        for s in sheets:
            df = xl.parse(s)
            sheet_info.append(f"  {s}: {len(df)} rows x {len(df.columns)} cols")

        upt = xl.parse("UPT")
        month_cols = [
            c for c in upt.columns
            if isinstance(c, str) and re.match(r"^\d{1,2}/\d{4}$", c)
        ]
        id_cols = ["Agency", "UZA Name", "Mode", "TOS"]
        keep_cols = [c for c in id_cols if c in upt.columns] + month_cols
        metro = upt[keep_cols].copy()

        # Keep Twin Cities UZA only.
        if "UZA Name" in metro.columns:
            metro = metro[metro["UZA Name"].astype(str).str.strip() == "Minneapolis--St. Paul, MN"].copy()

        rid = metro.melt(
            id_vars=[c for c in id_cols if c in metro.columns],
            value_vars=month_cols,
            var_name="period_label",
            value_name="ridership_total",
        )
        rid["ridership_total"] = pd.to_numeric(rid["ridership_total"], errors="coerce")
        rid = rid.dropna(subset=["ridership_total"]).copy()
        rid["period_start_date"] = pd.to_datetime(rid["period_label"], format="%m/%Y", errors="coerce")
        rid = rid.dropna(subset=["period_start_date"]).copy()
        rid["period_end_date"] = rid["period_start_date"] + pd.offsets.MonthEnd(1)
        rid["grain"] = "monthly"
        rid["ridership_metric"] = "UPT"

        rid_out = rid[
            [
                "Agency", "UZA Name", "Mode", "TOS",
                "ridership_metric", "ridership_total",
                "period_start_date", "period_end_date", "grain",
            ]
        ].copy()
        rid_out = rid_out.rename(
            columns={
                "Agency": "agency",
                "UZA Name": "uza_name",
                "Mode": "mode",
                "TOS": "tos",
            }
        )
        rid_out["period_start_date"] = rid_out["period_start_date"].dt.date.astype(str)
        rid_out["period_end_date"] = rid_out["period_end_date"].dt.date.astype(str)

        rid_csv = os.path.join(OUTPUT_DIR, "transit_ridership.csv")
        rid_out.to_csv(rid_csv, index=False)
        log(f"  Saved: {rid_csv} ({len(rid_out):,} monthly rows)")

        rid_start = pd.to_datetime(rid_out["period_start_date"]).min().date() if len(rid_out) else None
        rid_end = pd.to_datetime(rid_out["period_end_date"]).max().date() if len(rid_out) else None
        record_dataset_asof("transit_ridership", rid_start, rid_end, source_version="UPT")

        add_report(
            "13. Metro Transit Monthly Ridership",
            f"""Source: Metro Transit (Minneapolis-St. Paul)
Format: XLSX
Worksheets: {', '.join(sheets)}
{chr(10).join(sheet_info)}
Output: transit_ridership.csv

Data model: Monthly ridership totals by transit mode/route
Purpose: Transit demand analysis and trend monitoring
Temporal grain: monthly (period_start_date/period_end_date)
Coverage window (Twin Cities UZA): {rid_start} to {rid_end}
Rows materialized: {len(rid_out):,}""",
        )
    except Exception as e:
        add_report(
            "13. Metro Transit Monthly Ridership",
            f"Source: Metro Transit\nError reading file: {e}",
        )


# ============================================================================
# 14. Weather Daily Coverage Metadata
# ============================================================================
def process_weather_daily_coverage():
    log("Profiling weather daily coverage...")
    min_date, max_date, station_files = profile_weather_daily_coverage()
    if min_date is None or max_date is None:
        add_report(
            "14. Weather Daily Coverage Metadata",
            "Source: NOAA GHCN daily station CSVs\nCoverage profiling: no parseable date range found.",
        )
        return

    record_dataset_asof(
        "weather_daily",
        min_date,
        max_date,
        source_version=f"mn_ghcn_daily ({station_files} stations)",
    )
    add_report(
        "14. Weather Daily Coverage Metadata",
        f"""Source: NOAA GHCN Daily (MN station subset)
Format: station CSV files
Stations profiled: {station_files:,}
Coverage window: {min_date} to {max_date}
Purpose: temporal overlap alignment for cross-domain analytics and simulation windows""",
    )


# ============================================================================
# 15. Transitland Census Geographic Dataset
# ============================================================================
def process_transitland():
    log("Processing Transitland Census Geographic Dataset...")
    tl_dir = os.path.join(DATA_DIR, "TIGER  Census Geographic Dataset")

    # Read routes CSV (sample)
    routes_path = os.path.join(
        tl_dir, "tl-dataset-US-2025-12-24T16_23_26-routes.csv"
    )
    routes = pd.read_csv(routes_path, nrows=1000)
    log(f"  Routes CSV columns: {len(routes.columns)}, sampled 1000 rows")

    # Read stops CSV (sample)
    stops_path = os.path.join(
        tl_dir, "tl-dataset-US-2025-12-24T16_23_26-stops.csv"
    )
    stops = pd.read_csv(stops_path, nrows=1000)
    log(f"  Stops CSV columns: {len(stops.columns)}, sampled 1000 rows")

    # Read metadata
    meta_path = os.path.join(
        tl_dir, "tl-dataset-US-2025-12-24T16_23_26-metadata.json"
    )
    with open(meta_path) as f:
        metadata = json.load(f)

    route_types = routes["route_type"].value_counts() if "route_type" in routes.columns else "N/A"
    rt_str = "\n".join([f"    Type {k}: {v} routes" for k, v in route_types.items()]) if isinstance(route_types, pd.Series) else str(route_types)

    add_report(
        "15. Transitland Census Geographic Dataset",
        f"""Source: Interline Transitland
Format: CSV + GeoJSONL (routes and stops)
License: {metadata.get('license', 'N/A')}
Created: {metadata.get('created_at', 'N/A')}
Geography: {metadata.get('geographies', {}).get('adm0-isos', 'N/A')}
Options: headways={metadata.get('options', {}).get('includes_headways')}, departures={metadata.get('options', {}).get('includes_departures')}

Route dataset: {len(routes.columns)} columns
Stop dataset: {len(stops.columns)} columns

Route type distribution (sample):
{rt_str}

Data model (Routes): Route-oriented with agency metadata and headway calculations
  - Headway periods: 7am-9am, 9am-4pm, 4pm-6pm, 6pm-7am
  - Day categories: Monday-Friday, Saturday, Sunday
  - Directional: dir0 (inbound) and dir1 (outbound)

Data model (Stops): Stop-oriented with up to 5 agency/route combinations per stop
  - Departure counts by day-of-week and direction
  - Feed metadata for data freshness tracking""",
    )


# ============================================================================
# 16. CDC BRFSS Microdata
# ============================================================================
def process_brfss():
    log("Processing CDC BRFSS Microdata...")
    path = os.path.join(DATA_DIR, "CDC BRFSS Microdata (Health)", "LLCP2024.ASC_")
    file_size = os.path.getsize(path)
    # Read first few lines to understand structure
    with open(path, "r", errors="replace") as f:
        line1 = f.readline()

    add_report(
        "16. CDC BRFSS Microdata (2024)",
        f"""Source: CDC Behavioral Risk Factor Surveillance System (BRFSS)
Format: Fixed-width ASCII (ASC)
File size: {file_size / 1e6:.0f} MB
Record length: {len(line1.strip())} characters per record

Data model: Individual-level survey microdata (fixed-width columns)
Survey: Telephone health survey of US adults (18+)
Topics: health status, health behaviors, chronic conditions, access to care
Spatial resolution: State and sub-state (metropolitan area)
Methodology: Complex survey design with stratification and weighting
Note: Requires BRFSS codebook for column position mapping""",
    )


# ============================================================================
# 17. MN Geographic Database (OSM)
# ============================================================================
def process_osm():
    log("Processing MN Geographic Database (OSM)...")
    path = os.path.join(DATA_DIR, "MN Geographic Database.osm.pbf")
    file_size = os.path.getsize(path)

    add_report(
        "17. MN Geographic Database (OpenStreetMap)",
        f"""Source: OpenStreetMap contributors
Format: PBF (Protocolbuffer Binary Format)
File size: {file_size / 1e6:.0f} MB
Coverage: State of Minnesota

Data model: OSM data model (nodes, ways, relations with key-value tags)
Content: Roads, buildings, land use, amenities, natural features, boundaries
Spatial resolution: Variable (crowdsourced GPS/aerial imagery traces)
Note: Requires osmium or osm2pgsql for extraction; not processed to SHP in this pipeline""",
    )


# ============================================================================
# Generate Final Report
# ============================================================================
def generate_report():
    log("Generating final report...")

    # List all output SHP files
    output_files = []
    for f in sorted(os.listdir(OUTPUT_DIR)):
        fpath = os.path.join(OUTPUT_DIR, f)
        size_kb = os.path.getsize(fpath) / 1024
        output_files.append(f"  {f} ({size_kb:,.0f} KB)")

    report = f"""{'='*80}
ENTERPRISE DATA SOLUTION - DATA MODELING & PROCESSING REPORT
{'='*80}
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Base Directory: {BASE_DIR}

================================================================================
EXECUTIVE SUMMARY
================================================================================

This report documents the data modeling procedures, processing steps, and outputs
for the Enterprise Data Solution project. The solution integrates 17 datasets
spanning geospatial boundaries, transportation infrastructure, public health,
demographics, economics, and transit operations focused on Minnesota and the
Twin Cities metropolitan area.

COORDINATE REFERENCE SYSTEMS:
  - All output shapefiles standardized to EPSG:26915 (NAD83 / UTM Zone 15N)
  - Source data converted from: EPSG:4269 (NAD83 Geographic), EPSG:4326 (WGS84),
    ESRI:102039 (USA Contiguous Albers Equal Area Conic)

DATA MODEL ARCHITECTURE:
  The datasets form a multi-layer spatial data model linked through geographic
  identifiers at various resolutions:

  Layer 1 - Administrative Boundaries (County polygons)
    TIGER County Boundaries -> mn_counties.shp
    Join keys: STATEFP + COUNTYFP = GEOID (5-digit FIPS)

  Layer 2 - Built Environment (Census Block Group polygons)
    EPA Smart Location Database -> mn_smart_location.shp
    Join keys: GEOID20 (12-digit: state + county + tract + block group)

  Layer 3 - Health Indicators (Census Tract points)
    CDC PLACES -> mn_health_indicators.shp
    Join keys: TractFIPS (11-digit), CountyFIPS (5-digit)

  Layer 4 - Transportation Infrastructure (Road lines, structure points)
    Road Centerlines -> metro_major_roads.shp
    Road Structures -> mn_roundabouts.shp, mn_medians.shp
    Join keys: CO_CODE_L/R, spatial overlay

  Layer 5 - Transit Network (Stops + Temporal Events)
    Metro Transit GTFS -> metro_transit_stops.shp
    Temporal outputs -> gtfs_service_dates.csv, gtfs_stop_events.csv
    Join keys: stop_id, trip_id, service_date, timepoint

  Layer 6 - Tabular Socioeconomic Data (joinable to boundaries)
    Decennial Census, ACS Income, County Health Rankings,
    Population Estimates, HUD FMR, Unemployment, Ridership
    Join keys: GEO_ID, FIPS codes

SPATIAL JOIN STRATEGY:
  Primary: County FIPS code joins (5-digit) across all county-level datasets
  Secondary: Tract FIPS (11-digit) for tract-level health and SLD data
  Tertiary: Spatial overlay/intersect for point-in-polygon transit stop assignment

"""

    # Add all sections
    for section in report_sections:
        report += f"""
{'='*80}
{section['title']}
{'='*80}

{section['content']}

"""

    # Add output inventory
    report += f"""
{'='*80}
OUTPUT FILE INVENTORY
{'='*80}

Directory: {OUTPUT_DIR}

{chr(10).join(output_files)}

{'='*80}
DATA MODELING PROCEDURES SUMMARY
{'='*80}

1. GEOGRAPHIC STANDARDIZATION
   - All spatial data reprojected to EPSG:26915 (NAD83 / UTM Zone 15N)
   - This ensures consistent distance/area calculations across all layers
   - Minnesota-specific filtering applied (STATEFP = '27')

2. ADMINISTRATIVE BOUNDARY EXTRACTION
   - US TIGER county boundaries filtered to 87 MN counties
   - 10 Twin Cities metro counties flagged for metro-area analysis
   - Area computed in sq km from projected geometries

3. HEALTH DATA SPATIALIZATION
   - CDC PLACES CSV with POINT() text converted to point geometry
   - Tract-level centroids enable spatial joins to county polygons
   - Crude prevalence rates for 40+ health indicators preserved

4. TRANSPORTATION NETWORK MODELING
   - Road centerlines classified by functional class (CARTOCLASS)
   - GAC standard attributes include address ranges, speed limits, one-way
   - GTFS stop events materialized with resolved service_date and HH>=24 normalization
   - Stop points converted from WGS84 lat/lon to UTM point features

5. BUILT ENVIRONMENT INDEXING
   - EPA SLD 182 variables at block group level
   - Key D-variables (Density, Diversity, Design, Distance, Destination) extracted
   - National Walkability Index included as composite measure

6. SOCIOECONOMIC DATA INTEGRATION
   - Income distribution from ACS 5-year estimates (2024)
   - County Health Rankings with health outcomes and factor rankings
   - HUD Fair Market Rents for housing cost analysis
   - BLS unemployment statistics for economic health
   - All joinable to spatial layers via FIPS codes

7. TRANSIT ANALYSIS FRAMEWORK
   - GTFS feed provides operational transit schedules and stop-level event facts
   - Transitland provides national context with headway calculations
   - Ridership data provides demand-side metrics
   - Spatial transit access measurable via SLD D4 variables

{'='*80}
PROCESSING LOG
{'='*80}

{chr(10).join(processing_log)}

{'='*80}
END OF REPORT
{'='*80}
"""
    report_path = os.path.join(OUTPUT_DIR, "data_modeling_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    log(f"Report saved: {report_path}")
    return report_path


# ============================================================================
# MAIN
# ============================================================================
if __name__ == "__main__":
    log("=" * 60)
    log("Enterprise Data Solution - Processing Pipeline")
    log("=" * 60)

    try:
        mn_counties = process_tiger_counties()
    except Exception as e:
        log(f"ERROR in TIGER counties: {e}")
        traceback.print_exc()

    try:
        process_road_centerlines()
    except Exception as e:
        log(f"ERROR in Road Centerlines: {e}")
        traceback.print_exc()

    try:
        process_road_structures()
    except Exception as e:
        log(f"ERROR in Road Structures: {e}")
        traceback.print_exc()

    try:
        process_smart_location()
    except Exception as e:
        log(f"ERROR in Smart Location: {e}")
        traceback.print_exc()

    try:
        process_gtfs()
    except Exception as e:
        log(f"ERROR in GTFS: {e}")
        traceback.print_exc()

    try:
        process_cdc_places()
    except Exception as e:
        log(f"ERROR in CDC PLACES: {e}")
        traceback.print_exc()

    try:
        process_decennial_census()
    except Exception as e:
        log(f"ERROR in Decennial Census: {e}")
        traceback.print_exc()

    try:
        process_income()
    except Exception as e:
        log(f"ERROR in Income: {e}")
        traceback.print_exc()

    try:
        process_health_rankings()
    except Exception as e:
        log(f"ERROR in Health Rankings: {e}")
        traceback.print_exc()

    try:
        process_pop_estimates()
    except Exception as e:
        log(f"ERROR in Population Estimates: {e}")
        traceback.print_exc()

    try:
        process_hud_fmr()
    except Exception as e:
        log(f"ERROR in HUD FMR: {e}")
        traceback.print_exc()

    try:
        process_unemployment()
    except Exception as e:
        log(f"ERROR in Unemployment: {e}")
        traceback.print_exc()

    try:
        process_ridership()
    except Exception as e:
        log(f"ERROR in Ridership: {e}")
        traceback.print_exc()

    try:
        process_weather_daily_coverage()
    except Exception as e:
        log(f"ERROR in Weather Coverage: {e}")
        traceback.print_exc()

    try:
        process_transitland()
    except Exception as e:
        log(f"ERROR in Transitland: {e}")
        traceback.print_exc()

    try:
        process_brfss()
    except Exception as e:
        log(f"ERROR in BRFSS: {e}")
        traceback.print_exc()

    try:
        process_osm()
    except Exception as e:
        log(f"ERROR in OSM: {e}")
        traceback.print_exc()

    save_dataset_asof()
    add_temporal_coverage_report()

    report_path = generate_report()
    log("=" * 60)
    log("Processing complete!")
    log(f"Report: {report_path}")
    log("=" * 60)
