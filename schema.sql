-- ============================================================================
-- Enterprise Data Solution - Database Schema
-- PostgreSQL 17 + PostGIS 3.6 + pgRouting 4.0
-- Database: foodaccess
-- CRS: EPSG:26915 (NAD83 / UTM Zone 15N)
-- ============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
CREATE EXTENSION IF NOT EXISTS pgrouting;

-- ============================================================================
-- 1. GEOGRAPHIC REFERENCE TABLES
-- ============================================================================

-- County boundaries (from mn_counties.shp)
CREATE TABLE geo_counties (
    county_fips VARCHAR(5) PRIMARY KEY,       -- GEOID: e.g. '27053' = Hennepin
    state_fips VARCHAR(2) NOT NULL DEFAULT '27',
    county_name VARCHAR(50) NOT NULL,
    namelsad VARCHAR(100),
    classfp VARCHAR(2),
    mtfcc VARCHAR(5),
    csafp VARCHAR(3),
    cbsafp VARCHAR(5),
    funcstat VARCHAR(1),
    aland BIGINT,
    awater BIGINT,
    intptlat VARCHAR(11),
    intptlon VARCHAR(12),
    area_sqkm DECIMAL(10,2),
    is_metro BOOLEAN DEFAULT FALSE,
    geom GEOMETRY(MULTIPOLYGON, 26915) NOT NULL,

    -- Economic indicators (joined from LAUS)
    unemployment_rate DECIMAL(5,2),
    labor_force INTEGER,

    -- Static 2025 unemployment snapshot for 2026+ forward scenarios
    -- This is a non-temporal background attribute used when LAUS time series
    -- is not available (e.g., for 2026+ simulations where GTFS/weather exist
    -- but LAUS does not yet have 2026 data).
    unemployment_rate_2025 DECIMAL(5,2),

    CONSTRAINT valid_county_geom CHECK (ST_IsValid(geom))
);

CREATE INDEX idx_counties_geom ON geo_counties USING GIST(geom);
CREATE INDEX idx_counties_metro ON geo_counties(is_metro);

-- Census tracts (from mn_health_indicators.shp)
CREATE TABLE geo_tracts (
    tract_fips VARCHAR(11) PRIMARY KEY,       -- TRACT_FIPS: e.g. '27053000100'
    county_fips VARCHAR(5) REFERENCES geo_counties(county_fips),
    county_name VARCHAR(50),
    total_population INTEGER,
    geom GEOMETRY(POINT, 26915) NOT NULL,

    -- CDC PLACES health indicators (crude prevalence %)
    no_insurance_pct DECIMAL(5,2),            -- NO_INSUR (ACCESS2_CrudePrev)
    high_bp_pct DECIMAL(5,2),                 -- HIGH_BP (BPHIGH_CrudePrev)
    diabetes_pct DECIMAL(5,2),                -- DIABETES (DIABETES_CrudePrev)
    obesity_pct DECIMAL(5,2),                 -- OBESITY (OBESITY_CrudePrev)
    smoking_pct DECIMAL(5,2),                 -- SMOKING (CSMOKING_CrudePrev)
    mental_health_pct DECIMAL(5,2),           -- MNTL_HLTH (MHLTH_CrudePrev)
    depression_pct DECIMAL(5,2),              -- DEPRESSION (DEPRESSION_CrudePrev)
    poor_health_pct DECIMAL(5,2),             -- POOR_HLTH (GHLTH_CrudePrev)
    poor_sleep_pct DECIMAL(5,2)               -- POOR_SLEEP (SLEEP_CrudePrev)
);

CREATE INDEX idx_tracts_geom ON geo_tracts USING GIST(geom);
CREATE INDEX idx_tracts_county ON geo_tracts(county_fips);

-- Block groups (from mn_smart_location.shp)
CREATE TABLE geo_block_groups (
    bg_fips VARCHAR(12) PRIMARY KEY,          -- GEOID20: e.g. '270530001001'
    state_fips VARCHAR(2),
    county_fips VARCHAR(5) REFERENCES geo_counties(county_fips),
    tract_ce VARCHAR(6),
    blkgrp_ce VARCHAR(1),
    csa_name VARCHAR(100),
    cbsa_name VARCHAR(100),
    geom GEOMETRY(MULTIPOLYGON, 26915) NOT NULL,

    -- EPA SLD built environment indicators
    tot_pop INTEGER,                          -- TotPop
    count_hu INTEGER,                         -- CountHU (housing units)
    households INTEGER,                       -- HH
    tot_emp INTEGER,                          -- TotEmp
    gross_res_density DECIMAL(10,4),          -- D1A
    activity_density DECIMAL(10,4),           -- D1B
    jobs_per_hh DECIMAL(10,4),               -- D2A_JPHH
    road_network_density DECIMAL(10,4),       -- D3A
    intersection_density DECIMAL(10,4),       -- D3B
    dist_nearest_transit DECIMAL(10,4),       -- D4A
    jobs_auto_45 DECIMAL(12,2),               -- D5AR
    jobs_transit_45 DECIMAL(12,2),            -- D5AE
    walkability_index DECIMAL(5,2)            -- NatWalkInd (1-20 scale)
);

CREATE INDEX idx_bg_geom ON geo_block_groups USING GIST(geom);
CREATE INDEX idx_bg_county ON geo_block_groups(county_fips);
CREATE INDEX idx_bg_walkability ON geo_block_groups(walkability_index);

-- ============================================================================
-- 1B. TEMPORAL BACKBONE
-- ============================================================================

-- Conformed calendar dimension (one row per date).
CREATE TABLE dim_date (
    date_id DATE PRIMARY KEY,                 -- e.g. 2026-02-21
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,             -- 0=Mon .. 6=Sun
    week_of_year INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL,
    is_holiday BOOLEAN NOT NULL DEFAULT FALSE,
    holiday_name VARCHAR(100)
);

-- Conformed clock dimension (one row per second).
CREATE TABLE dim_time (
    time_id TIME PRIMARY KEY,                 -- 00:00:00 .. 23:59:59
    hour INTEGER NOT NULL,
    minute INTEGER NOT NULL,
    second INTEGER NOT NULL,
    minute_of_day INTEGER NOT NULL            -- 0..1439
);

-- Dataset freshness / coverage metadata.
CREATE TABLE dataset_asof (
    dataset_name VARCHAR(100) PRIMARY KEY,
    as_of_date DATE NOT NULL,                 -- snapshot extraction date
    coverage_start DATE NOT NULL,             -- earliest covered date
    coverage_end DATE NOT NULL,               -- latest covered date
    load_timestamp TIMESTAMP NOT NULL DEFAULT NOW(),
    source_version VARCHAR(100)
);

-- ============================================================================
-- 2. NETWORK TABLES
-- ============================================================================

-- Road network (from metro_major_roads.shp)
CREATE TABLE network_roads (
    segment_id SERIAL PRIMARY KEY,
    roadseg_id VARCHAR(50),                   -- ROADSEG_ID
    route_id VARCHAR(50),                     -- ROUTE_ID
    route_sys VARCHAR(10),                    -- ROUTE_SYS
    st_concat VARCHAR(200),                   -- ST_CONCAT (full street name)
    road_class VARCHAR(20),                   -- CARTOCLASS
    speed_limit INTEGER,                      -- SPEED_IMP
    oneway VARCHAR(2),                        -- ONEWAY
    funcls_fed VARCHAR(10),                   -- FUNCLS_FED
    num_lanes VARCHAR(10),                    -- NUM_LANES
    surf_type VARCHAR(30),                    -- SURF_TYPE
    co_name_l VARCHAR(50),                    -- CO_NAME_L
    co_name_r VARCHAR(50),                    -- CO_NAME_R
    co_code_l VARCHAR(5),                     -- CO_CODE_L
    co_code_r VARCHAR(5),                     -- CO_CODE_R
    zip_l VARCHAR(5),                         -- ZIP_L
    zip_r VARCHAR(5),                         -- ZIP_R
    eff_date DATE,                            -- EFF_DATE (NULL when sentinel)
    ret_date DATE,                            -- RET_DATE (NULL when sentinel)
    lifecycle_quality VARCHAR(20) DEFAULT 'unknown'
        CHECK (lifecycle_quality IN ('valid', 'unknown', 'sentinel')),
    length_m DECIMAL(12,2),                   -- LENGTH_M
    geom GEOMETRY(MULTILINESTRING, 26915) NOT NULL,

    -- pgRouting topology nodes
    source_node BIGINT,
    target_node BIGINT
);

CREATE INDEX idx_roads_geom ON network_roads USING GIST(geom);
CREATE INDEX idx_roads_class ON network_roads(road_class);
CREATE INDEX idx_roads_source ON network_roads(source_node);
CREATE INDEX idx_roads_target ON network_roads(target_node);
CREATE INDEX idx_roads_eff_date ON network_roads(eff_date);
CREATE INDEX idx_roads_ret_date ON network_roads(ret_date);
CREATE INDEX idx_roads_lifecycle_quality ON network_roads(lifecycle_quality);

-- Transit stops (from metro_transit_stops.shp)
CREATE TABLE network_transit_stops (
    stop_id VARCHAR(50) PRIMARY KEY,          -- stop_id
    stop_code VARCHAR(20),                    -- stop_code
    stop_name VARCHAR(200),                   -- stop_name
    stop_desc TEXT,                            -- stop_desc
    stop_lat DECIMAL(10,7),                   -- stop_lat
    stop_lon DECIMAL(10,7),                   -- stop_lon
    stop_url VARCHAR(500),                    -- stop_url
    location_type INTEGER,                    -- location_t
    wheelchair_accessible INTEGER,            -- wheelchair
    platform_code VARCHAR(10),                -- platform_c
    parent_station VARCHAR(50),               -- parent_sta
    level_id VARCHAR(50),                     -- level_id
    zone_id VARCHAR(20),                      -- zone_id
    geom GEOMETRY(POINT, 26915) NOT NULL,

    -- Derived: routes served count, avg headway (populate later)
    routes_served INTEGER,
    avg_headway_min INTEGER
);

CREATE INDEX idx_transit_geom ON network_transit_stops USING GIST(geom);

-- GTFS service-date bridge (calendar + exceptions expanded to concrete dates).
CREATE TABLE bridge_gtfs_service_date (
    service_id VARCHAR(50) NOT NULL,
    service_date DATE NOT NULL REFERENCES dim_date(date_id),
    feed_version VARCHAR(50) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (service_id, service_date, feed_version)
);

CREATE INDEX idx_gtfs_service_date_date ON bridge_gtfs_service_date(service_date);

-- GTFS stop-event fact table with normalized times.
CREATE TABLE fact_gtfs_stop_event (
    feed_version VARCHAR(50) NOT NULL,
    trip_id VARCHAR(50) NOT NULL,
    stop_id VARCHAR(50) REFERENCES network_transit_stops(stop_id),
    stop_sequence INTEGER NOT NULL,

    service_date DATE NOT NULL REFERENCES dim_date(date_id),
    day_offset SMALLINT NOT NULL DEFAULT 0,
    arrival_time TIME,
    departure_time TIME,

    arrival_time_raw VARCHAR(8),
    departure_time_raw VARCHAR(8),
    timepoint SMALLINT,
    load_timestamp TIMESTAMP NOT NULL DEFAULT NOW(),

    PRIMARY KEY (feed_version, trip_id, stop_id, stop_sequence, service_date)
);

CREATE INDEX idx_gtfs_stop_event_date ON fact_gtfs_stop_event(service_date);
CREATE INDEX idx_gtfs_stop_event_stop ON fact_gtfs_stop_event(stop_id);
CREATE INDEX idx_gtfs_stop_event_timepoint ON fact_gtfs_stop_event(timepoint);

-- Accessibility barriers - roundabouts (from mn_roundabouts.shp)
CREATE TABLE network_roundabouts (
    roundabout_id SERIAL PRIMARY KEY,
    city VARCHAR(100),                        -- CITY
    county VARCHAR(50),                       -- COUNTY
    intersection VARCHAR(200),                -- INTERSECTI
    on_highway VARCHAR(100),                  -- ON_HIGHWAY
    previous_intersection VARCHAR(200),       -- PREVIOUS_I
    roundabout_type VARCHAR(50),              -- TYPE
    bike_accommodation VARCHAR(100),          -- BIKE_ACCOM
    sidewalks VARCHAR(100),                   -- SIDEWALKS
    total_bypass INTEGER,                     -- TOTAL_BYPA
    min_50 VARCHAR(50),                       -- MINIMUM_50
    number_of INTEGER,                        -- NUMBER_OF_
    total_approaches INTEGER,                 -- TOTAL_APPR
    inscribed_diameter VARCHAR(50),           -- INSCRIBED_
    year_opened INTEGER,                      -- YEAR_OPENE
    opening_year_quality VARCHAR(20) DEFAULT 'unknown'
        CHECK (opening_year_quality IN ('known', 'unknown')),
    geom GEOMETRY(POINT, 26915) NOT NULL
);

CREATE INDEX idx_roundabouts_geom ON network_roundabouts USING GIST(geom);
CREATE INDEX idx_roundabouts_open_quality ON network_roundabouts(opening_year_quality);

-- Accessibility barriers - medians (from mn_medians.shp)
CREATE TABLE network_medians (
    median_id SERIAL PRIMARY KEY,
    route_id VARCHAR(50),                     -- ROUTE_ID
    from_measure DECIMAL(12,4),               -- FROM_MEASU
    to_measure DECIMAL(12,4),                 -- TO_MEASURE
    median_width VARCHAR(50),                 -- MEDIAN_WID
    median_type VARCHAR(10),                  -- MEDIAN_TYP
    median_type_desc VARCHAR(50),             -- MEDIAN_T_1
    median_structure VARCHAR(10),             -- MEDIAN_STR
    median_structure_desc VARCHAR(100),       -- MEDIAN_S_1
    geom GEOMETRY(MULTILINESTRINGZ, 26915) NOT NULL
);

CREATE INDEX idx_medians_geom ON network_medians USING GIST(geom);

-- ============================================================================
-- 3. SOCIOECONOMIC DATA (Tabular Joins)
-- ============================================================================

CREATE TABLE socioeconomic_data (
    geoid VARCHAR(15) PRIMARY KEY,            -- Matches bg_fips or tract_fips
    geoid_type VARCHAR(15),                   -- 'tract' or 'block_group'

    -- Demographics (Census P1)
    total_pop INTEGER,
    pop_white INTEGER,
    pop_black INTEGER,
    pop_asian INTEGER,
    pop_hispanic INTEGER,

    -- Income (ACS S1901)
    median_income INTEGER,
    pct_below_poverty DECIMAL(5,2),

    -- Housing (HUD FMR)
    rent_1br INTEGER,
    rent_2br INTEGER,
    rent_burden_pct DECIMAL(5,2),

    -- Vehicle access
    no_vehicle_pct DECIMAL(5,2),

    -- Food insecurity
    food_insecurity_rate DECIMAL(5,2),

    -- Calculated composite need score
    need_score DECIMAL(5,2) GENERATED ALWAYS AS (
        (COALESCE(pct_below_poverty, 0) * 0.35) +
        (COALESCE(rent_burden_pct, 0) * 0.25) +
        (COALESCE(no_vehicle_pct, 0) * 0.25) +
        (COALESCE(food_insecurity_rate, 0) * 0.15)
    ) STORED
);

CREATE INDEX idx_socio_type ON socioeconomic_data(geoid_type);
CREATE INDEX idx_socio_need ON socioeconomic_data(need_score);

-- Monthly/annual labor metrics with explicit period bounds.
CREATE TABLE laus_county (
    laus_id SERIAL PRIMARY KEY,
    county_fips VARCHAR(5) REFERENCES geo_counties(county_fips),
    period_label VARCHAR(20),                 -- e.g. Dec-25
    labor_force INTEGER,
    employed INTEGER,
    unemployed INTEGER,
    unemployment_rate DECIMAL(5,2),
    period_start_date DATE NOT NULL,
    period_end_date DATE NOT NULL,
    grain VARCHAR(10) NOT NULL CHECK (grain IN ('monthly', 'annual')),
    source_version VARCHAR(100),
    load_timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_laus_county_period ON laus_county(period_start_date, period_end_date);
CREATE INDEX idx_laus_county_fips ON laus_county(county_fips);

-- Monthly/annual ridership metrics with explicit period bounds.
CREATE TABLE transit_ridership (
    ridership_id SERIAL PRIMARY KEY,
    agency VARCHAR(200),
    uza_name VARCHAR(200),
    mode VARCHAR(20),
    tos VARCHAR(20),
    ridership_metric VARCHAR(30) NOT NULL DEFAULT 'UPT',
    ridership_total NUMERIC(14,2),
    period_start_date DATE NOT NULL,
    period_end_date DATE NOT NULL,
    grain VARCHAR(10) NOT NULL CHECK (grain IN ('monthly', 'annual')),
    source_version VARCHAR(100),
    load_timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_transit_ridership_period ON transit_ridership(period_start_date, period_end_date);
CREATE INDEX idx_transit_ridership_agency ON transit_ridership(agency);

-- ============================================================================
-- 4. SIMULATION-SPECIFIC TABLES
-- ============================================================================

-- Facilities (Distribution Centers and Warehouses)
CREATE TABLE facilities (
    facility_id SERIAL PRIMARY KEY,
    facility_type VARCHAR(20) CHECK (facility_type IN ('distribution_center', 'warehouse', 'food_bank', 'mobile_hub')),
    name VARCHAR(100),
    status VARCHAR(10) DEFAULT 'active' CHECK (status IN ('active', 'proposed', 'closed')),

    geom GEOMETRY(POINT, 26915) NOT NULL,
    lat DECIMAL(10,7),
    lon DECIMAL(10,7),

    -- Spatial joins (auto-populated via triggers)
    county_fips VARCHAR(5),
    tract_fips VARCHAR(11),
    bg_fips VARCHAR(12),

    -- Capacity constraints
    hourly_capacity INTEGER DEFAULT 50,
    daily_capacity INTEGER DEFAULT 400,
    parking_spaces INTEGER,
    ada_accessible BOOLEAN DEFAULT FALSE,

    -- Services
    has_pickup BOOLEAN DEFAULT TRUE,
    has_delivery BOOLEAN DEFAULT FALSE,
    hours_json JSONB,

    -- Cost modeling
    setup_cost DECIMAL(10,2),
    monthly_operating_cost DECIMAL(10,2),

    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_facilities_geom ON facilities USING GIST(geom);
CREATE INDEX idx_facilities_status ON facilities(status);

-- Synthetic agents (generated from population synthesis)
CREATE TABLE synthetic_agents (
    agent_id SERIAL PRIMARY KEY,
    run_id VARCHAR(50) NOT NULL,

    -- Demographics
    age INTEGER,
    race VARCHAR(20),
    household_size INTEGER,
    household_income INTEGER,

    -- Location
    home_geom GEOMETRY(POINT, 26915) NOT NULL,
    bg_fips VARCHAR(12),
    tract_fips VARCHAR(11),

    -- Accessibility profile
    mobility_type VARCHAR(20) CHECK (mobility_type IN (
        'mobile', 'limited_walking', 'wheelchair', 'transit_dependent', 'homebound'
    )),
    has_vehicle BOOLEAN,
    max_walk_distance_m INTEGER,

    -- Need intensity
    food_insecurity_risk DECIMAL(5,2),

    -- Behavioral calibration weight
    sample_weight DECIMAL(5,2) DEFAULT 1.0
);

CREATE INDEX idx_agents_run ON synthetic_agents(run_id);
CREATE INDEX idx_agents_geom ON synthetic_agents USING GIST(home_geom);
CREATE INDEX idx_agents_bg ON synthetic_agents(bg_fips);

-- Pre-calculated accessibility matrix
CREATE TABLE accessibility_matrix (
    matrix_id SERIAL PRIMARY KEY,
    agent_id INTEGER REFERENCES synthetic_agents(agent_id),
    facility_id INTEGER REFERENCES facilities(facility_id),

    -- Network distances
    euclidean_distance_m INTEGER,
    drive_distance_m INTEGER,
    walk_distance_m INTEGER,
    transit_time_min INTEGER,

    -- Feasibility flags
    can_walk BOOLEAN,
    can_drive BOOLEAN,
    can_transit BOOLEAN,
    requires_delivery BOOLEAN GENERATED ALWAYS AS (
        NOT (can_walk OR can_drive OR can_transit)
    ) STORED,

    -- Composite score (lower = better access)
    accessibility_score DECIMAL(8,2),

    UNIQUE(agent_id, facility_id)
);

CREATE INDEX idx_matrix_agent ON accessibility_matrix(agent_id);
CREATE INDEX idx_matrix_facility ON accessibility_matrix(facility_id);
CREATE INDEX idx_matrix_delivery ON accessibility_matrix(requires_delivery) WHERE requires_delivery = TRUE;

-- Simulation results
CREATE TABLE simulation_results (
    result_id SERIAL PRIMARY KEY,
    run_id VARCHAR(50) NOT NULL,
    facility_id INTEGER REFERENCES facilities(facility_id),
    scenario_name VARCHAR(100),

    simulation_date DATE,
    hour INTEGER,

    -- Outcomes
    predicted_visits INTEGER,
    predicted_deliveries INTEGER,
    avg_wait_time_min DECIMAL(5,2),
    capacity_utilization_pct DECIMAL(5,2),

    -- Equity metrics
    gini_accessibility DECIMAL(5,2),

    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_results_run ON simulation_results(run_id);
CREATE INDEX idx_results_facility ON simulation_results(facility_id);

-- ============================================================================
-- 5. VIEWS FOR ANALYSIS
-- ============================================================================

-- County summary view joining health, economic, and built environment data
CREATE VIEW vw_county_summary AS
SELECT
    c.county_fips,
    c.county_name,
    c.is_metro,
    c.area_sqkm,
    c.unemployment_rate,
    c.labor_force,
    COUNT(DISTINCT t.tract_fips) AS tract_count,
    AVG(t.diabetes_pct) AS avg_diabetes_pct,
    AVG(t.obesity_pct) AS avg_obesity_pct,
    AVG(t.no_insurance_pct) AS avg_no_insurance_pct,
    AVG(t.depression_pct) AS avg_depression_pct,
    COUNT(DISTINCT bg.bg_fips) AS block_group_count,
    AVG(bg.walkability_index) AS avg_walkability
FROM geo_counties c
LEFT JOIN geo_tracts t ON t.county_fips = c.county_fips
LEFT JOIN geo_block_groups bg ON bg.county_fips = c.county_fips
GROUP BY c.county_fips, c.county_name, c.is_metro, c.area_sqkm,
         c.unemployment_rate, c.labor_force;

-- Transit accessibility view
CREATE VIEW vw_transit_access AS
SELECT
    bg.bg_fips,
    bg.county_fips,
    bg.tot_pop,
    bg.walkability_index,
    bg.dist_nearest_transit,
    bg.jobs_transit_45,
    COUNT(ts.stop_id) AS transit_stops_nearby
FROM geo_block_groups bg
LEFT JOIN network_transit_stops ts
    ON ST_DWithin(bg.geom, ts.geom, 800)  -- 800m ~= 0.5 mile
GROUP BY bg.bg_fips, bg.county_fips, bg.tot_pop, bg.walkability_index,
         bg.dist_nearest_transit, bg.jobs_transit_45;

-- Daily projection of monthly/annual labor metrics.
CREATE VIEW vw_laus_daily AS
SELECT
    d.date_id,
    l.county_fips,
    l.unemployment_rate,
    l.grain
FROM laus_county l
JOIN dim_date d
    ON d.date_id BETWEEN l.period_start_date AND l.period_end_date;

-- Daily projection of monthly/annual ridership metrics.
CREATE VIEW vw_ridership_daily AS
SELECT
    d.date_id,
    r.agency,
    r.uza_name,
    r.mode,
    r.tos,
    r.ridership_metric,
    r.ridership_total,
    r.grain
FROM transit_ridership r
JOIN dim_date d
    ON d.date_id BETWEEN r.period_start_date AND r.period_end_date;
