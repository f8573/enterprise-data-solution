-- ============================================================================
-- Northstar Access Platform - Schema Extension
-- PostgreSQL 17 + PostGIS 3.6
-- Database: foodaccess
-- ============================================================================

-- ============================================================================
-- 1. SCENARIO MANAGEMENT TABLES
-- ============================================================================

-- Scenario runs metadata
CREATE TABLE IF NOT EXISTS scenario_runs (
    run_id VARCHAR(50) PRIMARY KEY,
    city_name VARCHAR(100) NOT NULL,
    county_fips VARCHAR(5) REFERENCES geo_counties(county_fips),
    is_twin_cities_metro BOOLEAN DEFAULT FALSE,
    start_date DATE NOT NULL,
    days INTEGER NOT NULL DEFAULT 365,
    suggest_sites BOOLEAN DEFAULT FALSE,
    scenario_name VARCHAR(100),
    status VARCHAR(20) NOT NULL DEFAULT 'queued',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP,
    error TEXT,
    
    CONSTRAINT valid_status CHECK (status IN ('queued', 'running_sites', 'running_sim', 'complete', 'failed'))
);

CREATE INDEX IF NOT EXISTS idx_scenario_runs_status ON scenario_runs(status);
CREATE INDEX IF NOT EXISTS idx_scenario_runs_city ON scenario_runs(city_name);
CREATE INDEX IF NOT EXISTS idx_scenario_runs_created ON scenario_runs(created_at);

-- Link scenarios to facilities
CREATE TABLE IF NOT EXISTS scenario_facilities (
    run_id VARCHAR(50) REFERENCES scenario_runs(run_id) ON DELETE CASCADE,
    facility_id INTEGER REFERENCES facilities(facility_id),
    is_new BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (run_id, facility_id)
);

CREATE INDEX IF NOT EXISTS idx_scenario_facilities_run ON scenario_facilities(run_id);

-- ============================================================================
-- 2. SIMULATION RESULTS TABLE
-- ============================================================================

-- Daily/hourly simulation results
CREATE TABLE IF NOT EXISTS simulation_results (
    result_id SERIAL PRIMARY KEY,
    run_id VARCHAR(50) REFERENCES scenario_runs(run_id) ON DELETE CASCADE,
    facility_id INTEGER REFERENCES facilities(facility_id),
    
    simulation_date DATE NOT NULL,
    simulation_hour INTEGER NOT NULL CHECK (simulation_hour >= 0 AND simulation_hour <= 23),
    
    -- Visit metrics
    visits INTEGER DEFAULT 0,
    deliveries INTEGER DEFAULT 0,
    
    -- Mode breakdown
    drive_visits INTEGER DEFAULT 0,
    transit_visits INTEGER DEFAULT 0,
    walk_visits INTEGER DEFAULT 0,
    delivery_visits INTEGER DEFAULT 0,
    
    -- Performance metrics
    avg_wait_time_minutes DECIMAL(5,2),
    utilization_rate DECIMAL(5,4),
    gini_coefficient DECIMAL(5,4),
    
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_simulation_results_run ON simulation_results(run_id);
CREATE INDEX IF NOT EXISTS idx_simulation_results_facility ON simulation_results(facility_id);
CREATE INDEX IF NOT EXISTS idx_simulation_results_date ON simulation_results(simulation_date);
CREATE INDEX IF NOT EXISTS idx_simulation_results_run_date ON simulation_results(run_id, simulation_date);

-- ============================================================================
-- 3. DATASET COVERAGE METADATA
-- ============================================================================

-- Dataset freshness / coverage metadata (if not already exists from process_data.py)
CREATE TABLE IF NOT EXISTS dataset_asof (
    dataset_name VARCHAR(100) PRIMARY KEY,
    as_of_date DATE NOT NULL,
    coverage_start DATE NOT NULL,
    coverage_end DATE NOT NULL,
    load_timestamp TIMESTAMP NOT NULL DEFAULT NOW(),
    source_version VARCHAR(100)
);

-- Insert initial coverage records for common datasets
INSERT INTO dataset_asof (dataset_name, coverage_start, coverage_end, source_version)
VALUES 
    ('GTFS', '2024-01-01', '2025-12-31', 'metro-transit-2024'),
    ('weather_daily', '2020-01-01', '2025-12-31', 'NOAA-GHCN'),
    ('socioeconomic_data', '2020-01-01', '2025-12-31', 'ACS-2020-2023')
ON CONFLICT (dataset_name) DO UPDATE SET
    coverage_start = EXCLUDED.coverage_start,
    coverage_end = EXCLUDED.coverage_end,
    source_version = EXCLUDED.source_version,
    load_timestamp = NOW();

-- ============================================================================
-- 4. FACILITIES TABLE ENHANCEMENTS
-- ============================================================================

-- Ensure facilities table has all needed columns
ALTER TABLE facilities 
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'active',
    ADD COLUMN IF NOT EXISTS bg_fips VARCHAR(12),
    ADD COLUMN IF NOT EXISTS tract_fips VARCHAR(11),
    ADD COLUMN IF NOT EXISTS county_fips VARCHAR(5),
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

CREATE INDEX IF NOT EXISTS idx_facilities_status ON facilities(status);
CREATE INDEX IF NOT EXISTS idx_facilities_county ON facilities(county_fips);

-- ============================================================================
-- 5. VIEWS FOR COMMON QUERIES
-- ============================================================================

-- View for active facilities with location info
CREATE OR REPLACE VIEW vw_active_facilities AS
SELECT 
    f.facility_id,
    f.name AS facility_name,
    f.facility_type,
    f.status,
    f.lat AS latitude,
    f.lon AS longitude,
    f.daily_capacity AS capacity_daily,
    f.has_pickup,
    f.has_delivery,
    f.ada_accessible,
    f.bg_fips,
    f.county_fips,
    c.county_name,
    c.is_metro
FROM facilities f
LEFT JOIN geo_counties c ON f.county_fips = c.county_fips
WHERE f.status = 'active';

-- View for transit access (Twin Cities metro only)
CREATE OR REPLACE VIEW vw_transit_access AS
SELECT 
    bg.bg_fips,
    bg.county_fips,
    bg.dist_nearest_transit,
    bg.walkability_index,
    c.is_metro,
    CASE 
        WHEN bg.dist_nearest_transit < 500 THEN 'high'
        WHEN bg.dist_nearest_transit < 1000 THEN 'medium'
        ELSE 'low'
    END as transit_access_level
FROM geo_block_groups bg
JOIN geo_counties c ON bg.county_fips = c.county_fips
WHERE c.is_metro = TRUE;

-- View for simulation summary
CREATE OR REPLACE VIEW vw_simulation_summary AS
SELECT 
    sr.run_id,
    sr.city_name,
    sr.county_fips,
    sr.scenario_name,
    sr.status,
    sr.created_at,
    sr.completed_at,
    COUNT(DISTINCT sr2.facility_id) as num_facilities,
    SUM(sr2.visits) as total_visits,
    SUM(sr2.deliveries) as total_deliveries,
    AVG(sr2.avg_wait_time_minutes) as avg_wait_time,
    AVG(sr2.utilization_rate) as avg_utilization
FROM scenario_runs sr
LEFT JOIN simulation_results sr2 ON sr.run_id = sr2.run_id
GROUP BY sr.run_id, sr.city_name, sr.county_fips, sr.scenario_name, sr.status, sr.created_at, sr.completed_at;

-- ============================================================================
-- 6. FUNCTIONS FOR SIMULATION
-- ============================================================================

-- Function to get or create a scenario run
CREATE OR REPLACE FUNCTION get_or_create_scenario_run(
    p_run_id VARCHAR(50),
    p_city_name VARCHAR(100),
    p_county_fips VARCHAR(5),
    p_is_metro BOOLEAN,
    p_start_date DATE,
    p_days INTEGER,
    p_scenario_name VARCHAR(100)
) RETURNS VARCHAR(50) AS $$
BEGIN
    INSERT INTO scenario_runs (
        run_id, city_name, county_fips, is_twin_cities_metro,
        start_date, days, scenario_name, status
    ) VALUES (
        p_run_id, p_city_name, p_county_fips, p_is_metro,
        p_start_date, p_days, p_scenario_name, 'queued'
    )
    ON CONFLICT (run_id) DO UPDATE SET
        updated_at = NOW()
    WHERE scenario_runs.run_id = p_run_id;
    
    RETURN p_run_id;
END;
$$ LANGUAGE plpgsql;

-- Function to aggregate simulation results by date range
CREATE OR REPLACE FUNCTION get_simulation_aggregates(
    p_run_id VARCHAR(50),
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL
) RETURNS TABLE (
    total_visits BIGINT,
    total_deliveries BIGINT,
    avg_wait_time DECIMAL(5,2),
    avg_utilization DECIMAL(5,4)
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        SUM(sr.visits)::BIGINT as total_visits,
        SUM(sr.deliveries)::BIGINT as total_deliveries,
        AVG(sr.avg_wait_time_minutes)::DECIMAL(5,2) as avg_wait_time,
        AVG(sr.utilization_rate)::DECIMAL(5,4) as avg_utilization
    FROM simulation_results sr
    WHERE sr.run_id = p_run_id
        AND (p_start_date IS NULL OR sr.simulation_date >= p_start_date)
        AND (p_end_date IS NULL OR sr.simulation_date <= p_end_date);
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- 7. TRIGGERS
-- ============================================================================

-- Auto-update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS update_scenario_runs_updated_at ON scenario_runs;
CREATE TRIGGER update_scenario_runs_updated_at
    BEFORE UPDATE ON scenario_runs
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
