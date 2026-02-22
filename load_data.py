"""
Enterprise Data Solution - Database Loading Pipeline
=====================================================
Loads processed shapefiles and tabular data into the PostGIS database.
Database: foodaccess (PostgreSQL 17 + PostGIS 3.6)

Usage:
    py load_data.py
"""

import os
import sys
import re
import warnings
from datetime import datetime, date

warnings.filterwarnings("ignore")

import pandas as pd
import geopandas as gpd
from sqlalchemy import create_engine, text

# ============================================================================
# Configuration
# ============================================================================
BASE_DIR = r"c:\Users\James\Downloads\enterprise-data-solution"
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

DB_USER = "postgres"
DB_PASS = "password"
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "foodaccess"

DB_URL = f"postgresql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(DB_URL)


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


def parse_date_safe(value):
    if value is None or pd.isna(value):
        return None
    try:
        return pd.to_datetime(value, errors="coerce").date()
    except Exception:
        return None


# ============================================================================
# 1. Load Counties (mn_counties.shp -> geo_counties)
# ============================================================================
def load_counties():
    log("Loading counties...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "mn_counties.shp"))

    records = []
    for _, row in gdf.iterrows():
        records.append({
            "county_fips": row["GEOID"],
            "state_fips": row["STATEFP"],
            "county_name": row["NAME"],
            "namelsad": row.get("NAMELSAD"),
            "classfp": row.get("CLASSFP"),
            "mtfcc": row.get("MTFCC"),
            "csafp": row.get("CSAFP"),
            "cbsafp": row.get("CBSAFP"),
            "funcstat": row.get("FUNCSTAT"),
            "aland": int(row["ALAND"]) if pd.notna(row.get("ALAND")) else None,
            "awater": int(row["AWATER"]) if pd.notna(row.get("AWATER")) else None,
            "intptlat": row.get("INTPTLAT"),
            "intptlon": row.get("INTPTLON"),
            "area_sqkm": float(row["AREA_SQKM"]) if pd.notna(row.get("AREA_SQKM")) else None,
            "is_metro": bool(row["IS_METRO"]),
        })

    with engine.connect() as conn:
        for rec in records:
            geom_wkt = gdf.loc[gdf["GEOID"] == rec["county_fips"], "geometry"].iloc[0].wkt
            conn.execute(text("""
                INSERT INTO geo_counties (
                    county_fips, state_fips, county_name, namelsad, classfp,
                    mtfcc, csafp, cbsafp, funcstat, aland, awater,
                    intptlat, intptlon, area_sqkm, is_metro, geom
                ) VALUES (
                    :county_fips, :state_fips, :county_name, :namelsad, :classfp,
                    :mtfcc, :csafp, :cbsafp, :funcstat, :aland, :awater,
                    :intptlat, :intptlon, :area_sqkm, :is_metro,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
                ON CONFLICT (county_fips) DO NOTHING
            """), {**rec, "geom_wkt": geom_wkt})
        conn.commit()

    log(f"  Loaded {len(records)} counties into geo_counties")


# ============================================================================
# 2. Load Health Indicators (mn_health_indicators.shp -> geo_tracts)
# ============================================================================
def load_tracts():
    log("Loading health indicators / tracts...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "mn_health_indicators.shp"))

    with engine.connect() as conn:
        for _, row in gdf.iterrows():
            tract_fips = str(row["TRACT_FIPS"]) if pd.notna(row.get("TRACT_FIPS")) else None
            if not tract_fips:
                continue

            county_fips_raw = str(row["CNTY_FIPS"]) if pd.notna(row.get("CNTY_FIPS")) else None
            # Ensure 5-digit county FIPS
            if county_fips_raw:
                county_fips = county_fips_raw.zfill(5)
            else:
                county_fips = None

            geom_wkt = row.geometry.wkt

            def safe_float(val):
                if pd.isna(val):
                    return None
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return None

            conn.execute(text("""
                INSERT INTO geo_tracts (
                    tract_fips, county_fips, county_name, total_population,
                    no_insurance_pct, high_bp_pct, diabetes_pct, obesity_pct,
                    smoking_pct, mental_health_pct, depression_pct,
                    poor_health_pct, poor_sleep_pct, geom
                ) VALUES (
                    :tract_fips, :county_fips, :county_name, :total_population,
                    :no_insurance_pct, :high_bp_pct, :diabetes_pct, :obesity_pct,
                    :smoking_pct, :mental_health_pct, :depression_pct,
                    :poor_health_pct, :poor_sleep_pct,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
                ON CONFLICT (tract_fips) DO NOTHING
            """), {
                "tract_fips": tract_fips,
                "county_fips": county_fips,
                "county_name": row.get("COUNTY"),
                "total_population": int(row["TOT_POP"]) if pd.notna(row.get("TOT_POP")) else None,
                "no_insurance_pct": safe_float(row.get("NO_INSUR")),
                "high_bp_pct": safe_float(row.get("HIGH_BP")),
                "diabetes_pct": safe_float(row.get("DIABETES")),
                "obesity_pct": safe_float(row.get("OBESITY")),
                "smoking_pct": safe_float(row.get("SMOKING")),
                "mental_health_pct": safe_float(row.get("MNTL_HLTH")),
                "depression_pct": safe_float(row.get("DEPRESSION")),
                "poor_health_pct": safe_float(row.get("POOR_HLTH")),
                "poor_sleep_pct": safe_float(row.get("POOR_SLEEP")),
                "geom_wkt": geom_wkt,
            })
        conn.commit()

    log(f"  Loaded {len(gdf)} tracts into geo_tracts")


# ============================================================================
# 3. Load Block Groups (mn_smart_location.shp -> geo_block_groups)
# ============================================================================
def load_block_groups():
    log("Loading block groups (Smart Location Database)...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "mn_smart_location.shp"))

    with engine.connect() as conn:
        batch = []
        for _, row in gdf.iterrows():
            bg_fips = str(row["GEOID20"]) if pd.notna(row.get("GEOID20")) else None
            if not bg_fips:
                continue

            state_fips = str(row["STATEFP"]) if pd.notna(row.get("STATEFP")) else None
            county_fips_raw = str(row["COUNTYFP"]) if pd.notna(row.get("COUNTYFP")) else None

            # Build 5-digit county FIPS from state + county
            if state_fips and county_fips_raw:
                county_fips = (state_fips + county_fips_raw).zfill(5)
            else:
                county_fips = None

            def safe_float(val):
                if pd.isna(val):
                    return None
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return None

            def safe_int(val):
                if pd.isna(val):
                    return None
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    return None

            geom_wkt = row.geometry.wkt

            conn.execute(text("""
                INSERT INTO geo_block_groups (
                    bg_fips, state_fips, county_fips, tract_ce, blkgrp_ce,
                    csa_name, cbsa_name,
                    tot_pop, count_hu, households, tot_emp,
                    gross_res_density, activity_density, jobs_per_hh,
                    road_network_density, intersection_density,
                    dist_nearest_transit, jobs_auto_45, jobs_transit_45,
                    walkability_index, geom
                ) VALUES (
                    :bg_fips, :state_fips, :county_fips, :tract_ce, :blkgrp_ce,
                    :csa_name, :cbsa_name,
                    :tot_pop, :count_hu, :households, :tot_emp,
                    :gross_res_density, :activity_density, :jobs_per_hh,
                    :road_network_density, :intersection_density,
                    :dist_nearest_transit, :jobs_auto_45, :jobs_transit_45,
                    :walkability_index,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
                ON CONFLICT (bg_fips) DO NOTHING
            """), {
                "bg_fips": bg_fips,
                "state_fips": state_fips,
                "county_fips": county_fips,
                "tract_ce": str(row.get("TRACTCE")) if pd.notna(row.get("TRACTCE")) else None,
                "blkgrp_ce": str(row.get("BLKGRPCE")) if pd.notna(row.get("BLKGRPCE")) else None,
                "csa_name": row.get("CSA_Name"),
                "cbsa_name": row.get("CBSA_Name"),
                "tot_pop": safe_int(row.get("TotPop")),
                "count_hu": safe_int(row.get("CountHU")),
                "households": safe_int(row.get("HH")),
                "tot_emp": safe_int(row.get("TotEmp")),
                "gross_res_density": safe_float(row.get("D1A")),
                "activity_density": safe_float(row.get("D1B")),
                "jobs_per_hh": safe_float(row.get("D2A_JPHH")),
                "road_network_density": safe_float(row.get("D3A")),
                "intersection_density": safe_float(row.get("D3B")),
                "dist_nearest_transit": safe_float(row.get("D4A")),
                "jobs_auto_45": safe_float(row.get("D5AR")),
                "jobs_transit_45": safe_float(row.get("D5AE")),
                "walkability_index": safe_float(row.get("NatWalkInd")),
                "geom_wkt": geom_wkt,
            })

        conn.commit()

    log(f"  Loaded {len(gdf)} block groups into geo_block_groups")


# ============================================================================
# 4. Load Roads (metro_major_roads.shp -> network_roads)
# ============================================================================
def load_roads():
    log("Loading road network...")
    from shapely.geometry import MultiLineString

    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "metro_major_roads.shp"))

    col_map = {
        "ROADSEG_ID": "roadseg_id", "ROUTE_ID": "route_id", "ROUTE_SYS": "route_sys",
        "ST_CONCAT": "st_concat", "CARTOCLASS": "road_class", "SPEED_IMP": "speed_limit",
        "ONEWAY": "oneway", "FUNCLS_FED": "funcls_fed", "NUM_LANES": "num_lanes",
        "SURF_TYPE": "surf_type", "CO_NAME_L": "co_name_l", "CO_NAME_R": "co_name_r",
        "CO_CODE_L": "co_code_l", "CO_CODE_R": "co_code_r", "ZIP_L": "zip_l",
        "ZIP_R": "zip_r", "EFF_DATE": "eff_date", "RET_DATE": "ret_date",
        "LENGTH_M": "length_m",
    }
    keep = list(col_map.keys()) + ["geometry"]
    gdf_sub = gdf[[c for c in keep if c in gdf.columns]].copy()
    gdf_sub = gdf_sub.rename(columns=col_map)
    gdf_sub["geometry"] = gdf_sub["geometry"].apply(
        lambda g: MultiLineString([g]) if g.geom_type == "LineString" else g
    )

    # Load via staging table (geoalchemy2 handles geometry)
    gdf_sub.to_postgis("network_roads_staging", engine, if_exists="replace", index=False)

    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO network_roads (
                roadseg_id, route_id, route_sys, st_concat, road_class,
                speed_limit, oneway, funcls_fed, num_lanes, surf_type,
                co_name_l, co_name_r, co_code_l, co_code_r,
                zip_l, zip_r, eff_date, ret_date, lifecycle_quality, length_m, geom
            )
            SELECT roadseg_id, route_id, route_sys, st_concat, road_class,
                speed_limit::integer, oneway, funcls_fed, num_lanes, surf_type,
                co_name_l, co_name_r, co_code_l, co_code_r,
                zip_l, zip_r,
                CASE
                    WHEN eff_date::date = DATE '1900-01-01' THEN NULL
                    ELSE eff_date::date
                END AS eff_date,
                CASE
                    WHEN ret_date::date = DATE '1900-01-01' THEN NULL
                    ELSE ret_date::date
                END AS ret_date,
                CASE
                    WHEN eff_date::date = DATE '1900-01-01' OR ret_date::date = DATE '1900-01-01'
                        THEN 'sentinel'
                    WHEN eff_date IS NULL AND ret_date IS NULL
                        THEN 'unknown'
                    ELSE 'valid'
                END AS lifecycle_quality,
                length_m,
                geometry
            FROM network_roads_staging
        """))
        conn.execute(text("DROP TABLE network_roads_staging"))
        conn.commit()

    log(f"  Loaded {len(gdf)} road segments into network_roads")


# ============================================================================
# 5. Load Transit Stops (metro_transit_stops.shp -> network_transit_stops)
# ============================================================================
def load_transit_stops():
    log("Loading transit stops...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "metro_transit_stops.shp"))

    with engine.connect() as conn:
        for _, row in gdf.iterrows():
            geom_wkt = row.geometry.wkt

            def safe_str(val):
                if pd.isna(val):
                    return None
                return str(val)

            def safe_int(val):
                if pd.isna(val):
                    return None
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    return None

            def safe_float(val):
                if pd.isna(val):
                    return None
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return None

            conn.execute(text("""
                INSERT INTO network_transit_stops (
                    stop_id, stop_code, stop_name, stop_desc,
                    stop_lat, stop_lon, stop_url, location_type,
                    wheelchair_accessible, platform_code, parent_station,
                    level_id, zone_id, geom
                ) VALUES (
                    :stop_id, :stop_code, :stop_name, :stop_desc,
                    :stop_lat, :stop_lon, :stop_url, :location_type,
                    :wheelchair_accessible, :platform_code, :parent_station,
                    :level_id, :zone_id,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
                ON CONFLICT (stop_id) DO NOTHING
            """), {
                "stop_id": safe_str(row.get("stop_id")),
                "stop_code": safe_str(row.get("stop_code")),
                "stop_name": safe_str(row.get("stop_name")),
                "stop_desc": safe_str(row.get("stop_desc")),
                "stop_lat": safe_float(row.get("stop_lat")),
                "stop_lon": safe_float(row.get("stop_lon")),
                "stop_url": safe_str(row.get("stop_url")),
                "location_type": safe_int(row.get("location_t")),
                "wheelchair_accessible": safe_int(row.get("wheelchair")),
                "platform_code": safe_str(row.get("platform_c")),
                "parent_station": safe_str(row.get("parent_sta")),
                "level_id": safe_str(row.get("level_id")),
                "zone_id": safe_str(row.get("zone_id")),
                "geom_wkt": geom_wkt,
            })
        conn.commit()

    log(f"  Loaded {len(gdf)} transit stops into network_transit_stops")


# ============================================================================
# 6. Load Roundabouts (mn_roundabouts.shp -> network_roundabouts)
# ============================================================================
def load_roundabouts():
    log("Loading roundabouts...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "mn_roundabouts.shp"))

    with engine.connect() as conn:
        for _, row in gdf.iterrows():
            geom_wkt = row.geometry.wkt

            def safe_str(val):
                if pd.isna(val):
                    return None
                return str(val)

            def safe_int(val):
                if pd.isna(val):
                    return None
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    return None

            year_opened = safe_int(row.get("YEAR_OPENE"))

            conn.execute(text("""
                INSERT INTO network_roundabouts (
                    city, county, intersection, on_highway,
                    previous_intersection, roundabout_type,
                    bike_accommodation, sidewalks, total_bypass,
                    min_50, number_of, total_approaches,
                    inscribed_diameter, year_opened, opening_year_quality, geom
                ) VALUES (
                    :city, :county, :intersection, :on_highway,
                    :previous_intersection, :roundabout_type,
                    :bike_accommodation, :sidewalks, :total_bypass,
                    :min_50, :number_of, :total_approaches,
                    :inscribed_diameter, :year_opened, :opening_year_quality,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
            """), {
                "city": safe_str(row.get("CITY")),
                "county": safe_str(row.get("COUNTY")),
                "intersection": safe_str(row.get("INTERSECTI")),
                "on_highway": safe_str(row.get("ON_HIGHWAY")),
                "previous_intersection": safe_str(row.get("PREVIOUS_I")),
                "roundabout_type": safe_str(row.get("TYPE")),
                "bike_accommodation": safe_str(row.get("BIKE_ACCOM")),
                "sidewalks": safe_str(row.get("SIDEWALKS")),
                "total_bypass": safe_int(row.get("TOTAL_BYPA")),
                "min_50": safe_str(row.get("MINIMUM_50")),
                "number_of": safe_int(row.get("NUMBER_OF_")),
                "total_approaches": safe_int(row.get("TOTAL_APPR")),
                "inscribed_diameter": safe_str(row.get("INSCRIBED_")),
                "year_opened": year_opened,
                "opening_year_quality": (
                    "unknown" if year_opened is None else "known"
                ),
                "geom_wkt": geom_wkt,
            })
        conn.commit()

    log(f"  Loaded {len(gdf)} roundabouts into network_roundabouts")


# ============================================================================
# 7. Load Medians (mn_medians.shp -> network_medians)
# ============================================================================
def load_medians():
    log("Loading medians...")
    gdf = gpd.read_file(os.path.join(OUTPUT_DIR, "mn_medians.shp"))

    with engine.connect() as conn:
        count = 0
        for _, row in gdf.iterrows():
            geom_wkt = row.geometry.wkt

            def safe_str(val):
                if pd.isna(val):
                    return None
                return str(val)

            def safe_float(val):
                if pd.isna(val):
                    return None
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return None

            conn.execute(text("""
                INSERT INTO network_medians (
                    route_id, from_measure, to_measure,
                    median_width, median_type, median_type_desc,
                    median_structure, median_structure_desc, geom
                ) VALUES (
                    :route_id, :from_measure, :to_measure,
                    :median_width, :median_type, :median_type_desc,
                    :median_structure, :median_structure_desc,
                    ST_GeomFromText(:geom_wkt, 26915)
                )
            """), {
                "route_id": safe_str(row.get("ROUTE_ID")),
                "from_measure": safe_float(row.get("FROM_MEASU")),
                "to_measure": safe_float(row.get("TO_MEASURE")),
                "median_width": safe_str(row.get("MEDIAN_WID")),
                "median_type": safe_str(row.get("MEDIAN_TYP")),
                "median_type_desc": safe_str(row.get("MEDIAN_T_1")),
                "median_structure": safe_str(row.get("MEDIAN_STR")),
                "median_structure_desc": safe_str(row.get("MEDIAN_S_1")),
                "geom_wkt": geom_wkt,
            })
            count += 1
            if count % 5000 == 0:
                conn.commit()
                log(f"    ...{count} medians loaded")

        conn.commit()

    log(f"  Loaded {count} medians into network_medians")


# ============================================================================
# 8. Load Socioeconomic Data (socioeconomic_data)
#
# Sources used (and what they provide):
#   - EPA Smart Location Database V3 (raw GDB) — block group level:
#       • total_pop       : TotPop  (2020 Decennial Census via SLD)
#       • pop_white       : White   (ACS 5-yr count of white Non-Hispanic residents)
#       • no_vehicle_pct  : Pct_AO0 (ACS 5-yr % HHs with 0 autos; stored 0–1, converted to %)
#       • pct_below_poverty : R_PCTLOWWAGE * 100  *** PROXY ONLY ***
#           R_PCTLOWWAGE = % of resident workers earning ≤$40k/yr (LEHD).
#           This is NOT the official poverty rate.  It is the closest
#           available BG-level deprivation measure in the SLD and is used
#           here as a placeholder until ACS B17001 tract-level poverty data
#           is downloaded.
#
#   - geo_tracts (already in DB) — tract level:
#       • total_pop : total_population (from CDC PLACES)
#
# Fields left NULL (data not available at sub-state level in this download):
#   pop_black, pop_asian, pop_hispanic — Decennial PL2020 is state-level only
#   median_income                      — ACS S1901 download is national-level only
#   rent_1br, rent_2br, rent_burden_pct— HUD FMR not extracted
#   food_insecurity_rate               — no BG/tract-level source available
# ============================================================================
def load_socioeconomic_data():
    log("Loading socioeconomic data...")

    # -------------------------------------------------------------------------
    # Part A: Block groups from SLD raw GDB
    # -------------------------------------------------------------------------
    import fiona

    GDB_PATH = os.path.join(
        BASE_DIR, "Data", "SmartLocationDatabaseV3", "SmartLocationDatabase.gdb"
    )
    MN_STATE_FP = "27"

    def safe_int(val):
        if val is None:
            return None
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return None

    def safe_float(val):
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    bg_count = 0
    with engine.connect() as conn:
        with fiona.open(GDB_PATH, layer="EPA_SLD_Database_V3") as src:
            for feature in src:
                props = feature["properties"]
                if props.get("STATEFP") != MN_STATE_FP:
                    continue

                geoid = str(props.get("GEOID20", "")).strip()
                if not geoid:
                    continue

                tot_pop = safe_int(props.get("TotPop"))
                pop_white = safe_int(props.get("White"))

                # Pct_AO0 is stored as a 0-1 decimal in SLD; convert to %
                pct_ao0 = safe_float(props.get("Pct_AO0"))
                no_vehicle_pct = round(pct_ao0 * 100, 2) if pct_ao0 is not None else None

                # R_PCTLOWWAGE is also 0-1 decimal; use as poverty proxy (see header note)
                r_lowwage = safe_float(props.get("R_PCTLOWWAGE"))
                pct_below_poverty = round(r_lowwage * 100, 2) if r_lowwage is not None else None

                conn.execute(text("""
                    INSERT INTO socioeconomic_data (
                        geoid, geoid_type,
                        total_pop, pop_white,
                        no_vehicle_pct, pct_below_poverty
                    ) VALUES (
                        :geoid, 'block_group',
                        :total_pop, :pop_white,
                        :no_vehicle_pct, :pct_below_poverty
                    )
                    ON CONFLICT (geoid) DO UPDATE SET
                        geoid_type        = EXCLUDED.geoid_type,
                        total_pop         = EXCLUDED.total_pop,
                        pop_white         = EXCLUDED.pop_white,
                        no_vehicle_pct    = EXCLUDED.no_vehicle_pct,
                        pct_below_poverty = EXCLUDED.pct_below_poverty
                """), {
                    "geoid": geoid,
                    "total_pop": tot_pop,
                    "pop_white": pop_white,
                    "no_vehicle_pct": no_vehicle_pct,
                    "pct_below_poverty": pct_below_poverty,
                })
                bg_count += 1

            conn.commit()

    log(f"  Loaded {bg_count} block group rows into socioeconomic_data")

    # -------------------------------------------------------------------------
    # Part B: Tracts from geo_tracts already in DB
    # Provides total_pop at the tract level; other fields left NULL.
    # -------------------------------------------------------------------------
    tract_count = 0
    with engine.connect() as conn:
        result = conn.execute(text(
            "SELECT tract_fips, total_population FROM geo_tracts"
        ))
        rows = result.fetchall()

        for tract_fips, total_population in rows:
            conn.execute(text("""
                INSERT INTO socioeconomic_data (geoid, geoid_type, total_pop)
                VALUES (:geoid, 'tract', :total_pop)
                ON CONFLICT (geoid) DO UPDATE SET
                    geoid_type = EXCLUDED.geoid_type,
                    total_pop  = EXCLUDED.total_pop
            """), {
                "geoid": tract_fips,
                "total_pop": total_population,
            })
            tract_count += 1

        conn.commit()

    log(f"  Loaded {tract_count} tract rows into socioeconomic_data")
    log(f"  Total socioeconomic_data rows: {bg_count + tract_count}")


# ============================================================================
# 9. Load Temporal Backbone (dim_date, dim_time)
# ============================================================================
def load_temporal_dimensions():
    log("Loading temporal backbone dimensions...")
    with engine.connect() as conn:
        conn.execute(text(
            """
            INSERT INTO dim_date (
                date_id, year, quarter, month, day, day_of_week, week_of_year,
                is_weekend, is_holiday, holiday_name
            )
            SELECT
                d::date,
                EXTRACT(YEAR FROM d)::int,
                EXTRACT(QUARTER FROM d)::int,
                EXTRACT(MONTH FROM d)::int,
                EXTRACT(DAY FROM d)::int,
                EXTRACT(ISODOW FROM d)::int - 1,
                EXTRACT(WEEK FROM d)::int,
                (EXTRACT(ISODOW FROM d)::int IN (6, 7)),
                FALSE,
                NULL
            FROM generate_series(
                DATE '1870-01-01',
                DATE '2100-12-31',
                INTERVAL '1 day'
            ) AS gs(d)
            ON CONFLICT (date_id) DO NOTHING
            """
        ))

        conn.execute(text(
            """
            INSERT INTO dim_time (
                time_id, hour, minute, second, minute_of_day
            )
            SELECT
                t::time,
                EXTRACT(HOUR FROM t)::int,
                EXTRACT(MINUTE FROM t)::int,
                EXTRACT(SECOND FROM t)::int,
                EXTRACT(HOUR FROM t)::int * 60 + EXTRACT(MINUTE FROM t)::int
            FROM generate_series(
                TIMESTAMP '2000-01-01 00:00:00',
                TIMESTAMP '2000-01-01 23:59:59',
                INTERVAL '1 second'
            ) AS gs(t)
            ON CONFLICT (time_id) DO NOTHING
            """
        ))
        conn.commit()

    with engine.connect() as conn:
        date_count = conn.execute(text("SELECT COUNT(*) FROM dim_date")).scalar()
        time_count = conn.execute(text("SELECT COUNT(*) FROM dim_time")).scalar()
    log(f"  dim_date: {date_count:,} rows")
    log(f"  dim_time: {time_count:,} rows")


# ============================================================================
# 10. Load dataset_asof metadata
# ============================================================================
def load_dataset_asof():
    path = os.path.join(OUTPUT_DIR, "dataset_asof.csv")
    if not os.path.exists(path):
        log("Skipping dataset_asof load (output/dataset_asof.csv not found).")
        return

    log("Loading dataset_asof metadata...")
    df = pd.read_csv(path)
    if len(df) == 0:
        log("  dataset_asof.csv is empty; nothing to load.")
        return

    with engine.connect() as conn:
        for row in df.itertuples(index=False):
            conn.execute(text(
                """
                INSERT INTO dataset_asof (
                    dataset_name, as_of_date, coverage_start, coverage_end, source_version
                ) VALUES (
                    :dataset_name, :as_of_date, :coverage_start, :coverage_end, :source_version
                )
                ON CONFLICT (dataset_name) DO UPDATE SET
                    as_of_date = EXCLUDED.as_of_date,
                    coverage_start = EXCLUDED.coverage_start,
                    coverage_end = EXCLUDED.coverage_end,
                    source_version = EXCLUDED.source_version,
                    load_timestamp = NOW()
                """
            ), {
                "dataset_name": str(getattr(row, "dataset_name")),
                "as_of_date": parse_date_safe(getattr(row, "as_of_date")),
                "coverage_start": parse_date_safe(getattr(row, "coverage_start")),
                "coverage_end": parse_date_safe(getattr(row, "coverage_end")),
                "source_version": str(getattr(row, "source_version", "") or ""),
            })
        conn.commit()

    log(f"  Loaded {len(df):,} dataset_asof rows")


# ============================================================================
# 11. Load LAUS monthly periods
# ============================================================================
def load_laus_county():
    path = os.path.join(OUTPUT_DIR, "laus_county.csv")
    if not os.path.exists(path):
        log("Skipping LAUS load (output/laus_county.csv not found).")
        return

    log("Loading LAUS monthly county table...")
    df = pd.read_csv(path)
    if len(df) == 0:
        log("  laus_county.csv is empty; nothing to load.")
        return

    df["period_start_date"] = pd.to_datetime(df["period_start_date"], errors="coerce").dt.date
    df["period_end_date"] = pd.to_datetime(df["period_end_date"], errors="coerce").dt.date
    for col in ["labor_force", "employed", "unemployed", "unemployment_rate"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["source_version"] = "laucntycur14"

    load_df = df[
        [
            "county_fips", "period_label",
            "labor_force", "employed", "unemployed", "unemployment_rate",
            "period_start_date", "period_end_date", "grain", "source_version",
        ]
    ].copy()

    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE laus_county"))
        conn.commit()

    load_df.to_sql("laus_county", engine, if_exists="append", index=False, method="multi", chunksize=5000)
    log(f"  Loaded {len(load_df):,} LAUS rows")


# ============================================================================
# 12. Load transit ridership monthly periods
# ============================================================================
def load_transit_ridership():
    path = os.path.join(OUTPUT_DIR, "transit_ridership.csv")
    if not os.path.exists(path):
        log("Skipping ridership load (output/transit_ridership.csv not found).")
        return

    log("Loading transit ridership table...")
    df = pd.read_csv(path)
    if len(df) == 0:
        log("  transit_ridership.csv is empty; nothing to load.")
        return

    df["period_start_date"] = pd.to_datetime(df["period_start_date"], errors="coerce").dt.date
    df["period_end_date"] = pd.to_datetime(df["period_end_date"], errors="coerce").dt.date
    df["ridership_total"] = pd.to_numeric(df["ridership_total"], errors="coerce")
    df["source_version"] = "UPT"

    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE transit_ridership"))
        conn.commit()

    df.to_sql("transit_ridership", engine, if_exists="append", index=False, method="multi", chunksize=5000)
    log(f"  Loaded {len(df):,} transit ridership rows")


# ============================================================================
# 13. Load GTFS service-date bridge
# ============================================================================
def load_gtfs_service_dates():
    path = os.path.join(OUTPUT_DIR, "gtfs_service_dates.csv")
    if not os.path.exists(path):
        log("Skipping GTFS service-date bridge load (output/gtfs_service_dates.csv not found).")
        return

    log("Loading GTFS service-date bridge...")
    df = pd.read_csv(path)
    if len(df) == 0:
        log("  gtfs_service_dates.csv is empty; nothing to load.")
        return

    df["service_date"] = pd.to_datetime(df["service_date"], errors="coerce").dt.date
    df["is_active"] = df["is_active"].astype(str).str.lower().isin(["1", "true", "t", "yes"])
    df["service_id"] = df["service_id"].astype(str)
    df["feed_version"] = df["feed_version"].astype(str)
    df = df.dropna(subset=["service_date"])

    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE bridge_gtfs_service_date"))
        conn.commit()

    df.to_sql("bridge_gtfs_service_date", engine, if_exists="append", index=False, method="multi", chunksize=10000)
    log(f"  Loaded {len(df):,} bridge_gtfs_service_date rows")


# ============================================================================
# 14. Load GTFS stop-event fact table
# ============================================================================
def load_gtfs_stop_events():
    path = os.path.join(OUTPUT_DIR, "gtfs_stop_events.csv")
    if not os.path.exists(path):
        log("Skipping GTFS stop-event load (output/gtfs_stop_events.csv not found).")
        return

    log("Loading GTFS stop-event fact table...")

    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE fact_gtfs_stop_event"))
        conn.commit()

    total_loaded = 0
    bad_time_rows = 0

    for chunk in pd.read_csv(path, dtype=str, keep_default_na=False, chunksize=100000):
        chunk["service_date"] = pd.to_datetime(chunk["service_date"], errors="coerce").dt.date
        chunk["stop_sequence"] = pd.to_numeric(chunk["stop_sequence"], errors="coerce")
        chunk["day_offset"] = pd.to_numeric(chunk["day_offset"], errors="coerce").fillna(0).astype(int)
        chunk["timepoint"] = pd.to_numeric(chunk["timepoint"], errors="coerce").astype("Int64")

        for time_col in ["arrival_time", "departure_time"]:
            chunk[time_col] = chunk[time_col].replace("", pd.NA)
            chunk[time_col] = pd.to_datetime(chunk[time_col], format="%H:%M:%S", errors="coerce").dt.time

        def parse_hour(raw):
            if raw is None or raw == "":
                return None
            m = re.match(r"^(\d{1,3}):([0-5]\d):([0-5]\d)$", str(raw).strip())
            return int(m.group(1)) if m else None

        arr_hour = chunk["arrival_time_raw"].apply(parse_hour)
        dep_hour = chunk["departure_time_raw"].apply(parse_hour)
        parse_bad = (
            (~chunk["arrival_time_raw"].isin(["", None])) & arr_hour.isna()
        ) | (
            (~chunk["departure_time_raw"].isin(["", None])) & dep_hour.isna()
        )
        bad_time_rows += int(parse_bad.sum())

        offset_without_24h = (
            (chunk["day_offset"] > 0)
            & arr_hour.fillna(-1).lt(24)
            & dep_hour.fillna(-1).lt(24)
        )
        if offset_without_24h.any():
            raise ValueError("Detected day_offset > 0 with no raw HH>=24 evidence in GTFS stop events.")

        chunk = chunk.dropna(subset=["feed_version", "trip_id", "stop_id", "stop_sequence", "service_date"])
        chunk["stop_sequence"] = chunk["stop_sequence"].astype(int)

        load_chunk = chunk[
            [
                "feed_version", "trip_id", "stop_id", "stop_sequence",
                "service_date", "day_offset", "arrival_time", "departure_time",
                "arrival_time_raw", "departure_time_raw", "timepoint",
            ]
        ].copy()

        load_chunk.to_sql(
            "fact_gtfs_stop_event",
            engine,
            if_exists="append",
            index=False,
            method="multi",
            chunksize=20000,
        )
        total_loaded += len(load_chunk)
        log(f"    ...{total_loaded:,} fact rows loaded")

    if bad_time_rows > 0:
        log(f"  WARNING: {bad_time_rows:,} rows had non-parseable arrival/departure raw times.")

    with engine.connect() as conn:
        bad_hour_count = conn.execute(text(
            """
            SELECT COUNT(*) FROM fact_gtfs_stop_event
            WHERE (arrival_time IS NOT NULL AND EXTRACT(HOUR FROM arrival_time) NOT BETWEEN 0 AND 23)
               OR (departure_time IS NOT NULL AND EXTRACT(HOUR FROM departure_time) NOT BETWEEN 0 AND 23)
            """
        )).scalar()
    if bad_hour_count > 0:
        raise ValueError("GTFS unit check failed: normalized arrival/departure hour is outside 0..23.")

    log(f"  Loaded {total_loaded:,} fact_gtfs_stop_event rows")


# ============================================================================
# 15. Populate static unemployment snapshot for 2026+ scenarios
# ============================================================================
def populate_static_unemployment_2025():
    """
    Populate geo_counties.unemployment_rate_2025 from LAUS data.
    
    This creates a static snapshot of late 2025 unemployment rates that can be
    used as a background attribute for 2026+ forward scenarios where time-varying
    LAUS data is not available.
    
    Uses the latest available 2025 month (e.g., November 2025) for each county.
    """
    log("Populating static unemployment_rate_2025 snapshot...")
    
    with engine.connect() as conn:
        # Check if LAUS data exists
        result = conn.execute(text("SELECT COUNT(*) FROM laus_county"))
        if result.scalar() == 0:
            log("  No LAUS data available; skipping static unemployment population")
            return
        
        # Get the latest 2025 unemployment rate per county
        # We use the latest available period within 2025
        conn.execute(text("""
            UPDATE geo_counties c
            SET unemployment_rate_2025 = l.unemployment_rate
            FROM laus_county l
            WHERE c.county_fips = l.county_fips
              AND l.period_start_date = (
                  SELECT MAX(period_start_date) 
                  FROM laus_county 
                  WHERE county_fips = l.county_fips
                    AND period_start_date <= '2025-12-31'
              )
        """))
        conn.commit()
        
        # Report how many counties were updated
        result = conn.execute(text(
            "SELECT COUNT(*) FROM geo_counties WHERE unemployment_rate_2025 IS NOT NULL"
        ))
        updated = result.scalar()
        log(f"  Updated unemployment_rate_2025 for {updated} counties")
        
        # Show sample values
        result = conn.execute(text("""
            SELECT county_name, unemployment_rate_2025
            FROM geo_counties
            WHERE unemployment_rate_2025 IS NOT NULL
            ORDER BY unemployment_rate_2025 DESC
            LIMIT 5
        """))
        top5 = result.fetchall()
        if top5:
            log("  Top 5 counties by unemployment_rate_2025:")
            for name, rate in top5:
                log(f"    {name}: {rate}%")


# ============================================================================
# 16. Ensure dataset_asof has default entries for all expected datasets
# ============================================================================
def populate_missing_dataset_asof_defaults():
    """
    Ensure dataset_asof has entries for all expected datasets.
    
    If processing didn't create entries for certain datasets, we add placeholder
    entries with appropriate coverage windows for the implementation plan.
    """
    log("Checking dataset_asof completeness...")
    
    expected_datasets = {
        "Socioeconomic": (date(2020, 1, 1), date(2025, 12, 31), "EPA_SLD_V3_ACS_2024"),
        "Facilities": (date(2024, 1, 1), date(2025, 12, 31), "generated"),
        "SyntheticAgents": (date(2024, 1, 1), date(2025, 12, 31), "generated"),
    }
    
    with engine.connect() as conn:
        for dataset_name, (start, end, version) in expected_datasets.items():
            # Check if entry exists
            result = conn.execute(text(
                "SELECT COUNT(*) FROM dataset_asof WHERE dataset_name = :name"
            ), {"name": dataset_name})
            
            if result.scalar() == 0:
                # Insert placeholder entry
                conn.execute(text("""
                    INSERT INTO dataset_asof (
                        dataset_name, as_of_date, coverage_start, coverage_end, source_version
                    ) VALUES (
                        :name, :as_of, :start, :end, :version
                    )
                    ON CONFLICT (dataset_name) DO NOTHING
                """), {
                    "name": dataset_name,
                    "as_of": date.today(),
                    "start": start,
                    "end": end,
                    "version": version
                })
                log(f"  Added placeholder entry for {dataset_name}")
        
        conn.commit()


# ============================================================================
# 17. Validate dataset coverage overlap for cross-domain analytics
# ============================================================================
SCENARIO_DEPENDENCIES = {
    "historical_2025": {
        "required": ["LAUS", "transit_ridership"],
        "optional": ["GTFS", "weather_daily"],
        "description": "2025 historical analysis with time-varying unemployment"
    },
    "forward_2026": {
        "required": ["GTFS", "weather_daily"],
        "optional": ["LAUS", "transit_ridership"],
        "description": "2026+ forward simulation with transit and weather; LAUS optional"
    },
}


def validate_dataset_coverage_overlap_for_scenario(scenario_type: str = "forward_2026"):
    """
    Validate coverage overlap for a specific scenario type.
    
    Args:
        scenario_type: Either "historical_2025" or "forward_2026"
        
    This implements the plan to treat LAUS as non-blocking for 2026+ scenarios:
    - For 2026+: Only GTFS and weather are required; LAUS is optional
    - For 2025: LAUS is required; GTFS is optional
    """
    if scenario_type not in SCENARIO_DEPENDENCIES:
        raise ValueError(f"Unknown scenario type: {scenario_type}")
    
    config = SCENARIO_DEPENDENCIES[scenario_type]
    required = config["required"]
    optional = config["optional"]
    
    log(f"Validating coverage for '{scenario_type}': {config['description']}")
    log(f"  Required datasets: {', '.join(required)}")
    log(f"  Optional datasets: {', '.join(optional)}")

    with engine.connect() as conn:
        rows = conn.execute(text(
            """
            SELECT dataset_name, coverage_start, coverage_end
            FROM dataset_asof
            """
        )).fetchall()

    present = {r[0]: (r[1], r[2]) for r in rows}
    
    # Check required datasets
    missing_required = [d for d in required if d not in present]
    if missing_required:
        log(f"  WARNING: Missing required datasets: {', '.join(missing_required)}")
        return False
    
    # Compute overlap for required datasets only
    required_coverage = {d: present[d] for d in required if d in present}
    if not required_coverage:
        log("  WARNING: No required datasets have coverage metadata")
        return False
    
    latest_start = max(v[0] for v in required_coverage.values())
    earliest_end = min(v[1] for v in required_coverage.values())
    
    if latest_start > earliest_end:
        raise RuntimeError(
            f"No overlapping coverage window across required datasets for {scenario_type} "
            f"({', '.join(required)}). Latest start: {latest_start}, Earliest end: {earliest_end}"
        )

    log(f"  Effective overlap window for {scenario_type}: {latest_start} to {earliest_end}")
    
    # Report optional dataset availability
    missing_optional = [d for d in optional if d not in present]
    if missing_optional:
        log(f"  Optional datasets not available (non-blocking): {', '.join(missing_optional)}")
    
    available_optional = [d for d in optional if d in present]
    if available_optional:
        log(f"  Optional datasets available: {', '.join(available_optional)}")
    
    return True


def validate_dataset_coverage_overlap():
    """
    Validate coverage overlap for both scenario types.
    
    This replaces the old function that required all datasets to overlap.
    Now we validate each scenario type separately, allowing LAUS to not block 2026+.
    """
    log("Validating coverage overlap for all scenario types...")
    
    for scenario_type in SCENARIO_DEPENDENCIES.keys():
        try:
            validate_dataset_coverage_overlap_for_scenario(scenario_type)
        except RuntimeError as e:
            log(f"  FAILED validation for {scenario_type}: {e}")
        except Exception as e:
            log(f"  ERROR validating {scenario_type}: {e}")


# ============================================================================
# MAIN
# ============================================================================
if __name__ == "__main__":
    log("=" * 60)
    log("Enterprise Data Solution - Loading Data into PostGIS")
    log("=" * 60)

    try:
        # Test connection
        with engine.connect() as conn:
            result = conn.execute(text("SELECT PostGIS_Version()"))
            version = result.scalar()
            log(f"Connected to PostGIS {version}")
    except Exception as e:
        log(f"ERROR: Cannot connect to database: {e}")
        sys.exit(1)

    loaders = [
        ("Counties", load_counties),
        ("Tracts/Health", load_tracts),
        ("Block Groups", load_block_groups),
        ("Roads", load_roads),
        ("Transit Stops", load_transit_stops),
        ("Roundabouts", load_roundabouts),
        ("Medians", load_medians),
        ("Socioeconomic Data", load_socioeconomic_data),
        ("Temporal Dimensions", load_temporal_dimensions),
        ("Dataset Coverage Metadata", load_dataset_asof),
        ("LAUS County", load_laus_county),
        ("Transit Ridership", load_transit_ridership),
        ("GTFS Service-Date Bridge", load_gtfs_service_dates),
        ("GTFS Stop Events", load_gtfs_stop_events),
        ("Static Unemployment 2025", populate_static_unemployment_2025),
        ("Dataset AsOf Defaults", populate_missing_dataset_asof_defaults),
        ("Coverage Overlap Validation", validate_dataset_coverage_overlap),
    ]

    for name, func in loaders:
        try:
            func()
        except Exception as e:
            log(f"ERROR loading {name}: {e}")
            import traceback
            traceback.print_exc()

    # Final verification
    log("=" * 60)
    log("Verifying loaded data...")
    with engine.connect() as conn:
        tables = [
            "geo_counties", "geo_tracts", "geo_block_groups",
            "network_roads", "network_transit_stops",
            "network_roundabouts", "network_medians",
            "socioeconomic_data",
            "dim_date", "dim_time", "dataset_asof",
            "laus_county", "transit_ridership",
            "bridge_gtfs_service_date", "fact_gtfs_stop_event",
        ]
        for table in tables:
            result = conn.execute(text(f"SELECT COUNT(*) FROM {table}"))
            count = result.scalar()
            log(f"  {table}: {count:,} rows")

    log("=" * 60)
    log("Data loading complete!")
    log("=" * 60)
