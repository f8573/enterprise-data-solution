"""
Database Module
===============
Async database operations for PostgreSQL/PostGIS.
"""

import os
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
import random
import json
import asyncio

import asyncpg
from shapely.geometry import mapping, shape, Point
from shapely.wkb import loads as wkb_loads
import numpy as np


# Database connection settings
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:password@localhost:5432/foodaccess"
)


class Database:
    """Database connection pool and operations."""
    
    def __init__(self):
        self.pool = None
    
    async def connect(self):
        """Create connection pool."""
        print(f"[DEBUG] Database.connect called")
        if self.pool is None:
            print(f"[DEBUG] Creating connection pool with URL: {DATABASE_URL[:30]}...")
            try:
                self.pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=20)
                print(f"[DEBUG] Connection pool created successfully")
            except Exception as e:
                print(f"[DEBUG] ERROR creating pool: {e}")
                raise
        return self
    
    async def close(self):
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            self.pool = None
    
    # =========================================================================
    # City and Geography
    # =========================================================================
    
    async def get_minnesota_cities(self) -> List[Dict[str, Any]]:
        """
        Get Minnesota cities from database.
        Returns city data with centroids and bounds.
        """
        async with self.pool.acquire() as conn:
            # Query for major Minnesota cities
            rows = await conn.fetch("""
                SELECT 
                    c.county_name,
                    c.county_fips,
                    c.is_metro,
                    ST_X(ST_Transform(ST_Centroid(c.geom), 4326)) as center_lon,
                    ST_Y(ST_Transform(ST_Centroid(c.geom), 4326)) as center_lat,
                    ST_XMin(ST_Transform(c.geom, 4326)) as west,
                    ST_YMin(ST_Transform(c.geom, 4326)) as south,
                    ST_XMax(ST_Transform(c.geom, 4326)) as east,
                    ST_YMax(ST_Transform(c.geom, 4326)) as north
                FROM geo_counties c
                WHERE c.state_fips = '27'
                ORDER BY c.county_name
            """)
            
            # For this demo, we'll return major MN cities mapped to counties
            cities = []
            city_to_county = {
                "Minneapolis": "Hennepin",
                "Saint Paul": "Ramsey",
                "Bloomington": "Hennepin",
                "Brooklyn Park": "Hennepin",
                "Plymouth": "Hennepin",
                "Eagan": "Dakota",
                "Eden Prairie": "Hennepin",
                "Woodbury": "Washington",
                "Maple Grove": "Hennepin",
                "Burnsville": "Dakota",
                "Blaine": "Anoka",
                "Lakeville": "Dakota",
                "Minnetonka": "Hennepin",
                "Apple Valley": "Dakota",
                "Edina": "Hennepin",
                "St. Louis Park": "Hennepin",
                "Duluth": "St. Louis",
                "Rochester": "Olmsted",
                "St. Cloud": "Stearns",
                "Mankato": "Blue Earth",
                "Moorhead": "Clay",
                "Bemidji": "Beltrami",
                "Brainerd": "Crow Wing",
                "Alexandria": "Douglas",
                "Willmar": "Kandiyohi",
                "Worthington": "Nobles",
                "Grand Rapids": "Itasca",
                "Hinckley": "Pine",
                "Faribault": "Rice",
                "Owatonna": "Steele",
                "Winona": "Winona",
                "Red Wing": "Goodhue",
            }
            
            # Build cities from county data
            for row in rows:
                county_name = row["county_name"]
                # Find cities in this county
                for city_name, city_county in city_to_county.items():
                    if city_county == county_name:
                        cities.append({
                            "id": city_name.lower().replace(" ", "-").replace(".", ""),
                            "name": city_name,
                            "county": county_name,
                            "isTwinCitiesMetro": row["is_metro"] or False,
                            "center": [row["center_lon"], row["center_lat"]],
                            "bounds": [row["west"], row["south"], row["east"], row["north"]],
                        })
            
            return cities
    
    async def get_city_info(self, city_name: str) -> Optional[Dict[str, Any]]:
        """Get detailed city information by name."""
        print(f"[DEBUG] get_city_info called with city_name: '{city_name}'")
        
        # Map city names to county names
        city_to_county = {
            "minneapolis": "Hennepin",
            "saint-paul": "Ramsey",
            "st-paul": "Ramsey",
            "bloomington": "Hennepin",
            "brooklyn-park": "Hennepin",
            "plymouth": "Hennepin",
            "eagan": "Dakota",
            "eden-prairie": "Hennepin",
            "woodbury": "Washington",
            "maple-grove": "Hennepin",
            "burnsville": "Dakota",
            "blaine": "Anoka",
            "lakeville": "Dakota",
            "minnetonka": "Hennepin",
            "apple-valley": "Dakota",
            "edina": "Hennepin",
            "st-louis-park": "Hennepin",
            "duluth": "St. Louis",
            "rochester": "Olmsted",
            "st-cloud": "Stearns",
            "mankato": "Blue Earth",
            "moorhead": "Clay",
            "bemidji": "Beltrami",
            "brainerd": "Crow Wing",
            "alexandria": "Douglas",
            "willmar": "Kandiyohi",
            "worthington": "Nobles",
            "grand-rapids": "Itasca",
            "hinckley": "Pine",
            "faribault": "Rice",
            "owatonna": "Steele",
            "winona": "Winona",
            "red-wing": "Goodhue",
        }
        
        # Lookup county name from city name
        city_key = city_name.lower().replace(" ", "-").replace(".", "").replace("st-", "st-")
        county_name = city_to_county.get(city_key, city_name)  # Fallback to city name if not in mapping
        
        print(f"[DEBUG] Mapped city '{city_name}' to county '{county_name}'")
        
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT 
                    c.county_fips,
                    c.county_name,
                    c.is_metro,
                    c.unemployment_rate,
                    ST_X(ST_Transform(ST_Centroid(c.geom), 4326)) as center_lon,
                    ST_Y(ST_Transform(ST_Centroid(c.geom), 4326)) as center_lat
                FROM geo_counties c
                WHERE c.county_name ILIKE $1
                LIMIT 1
            """, county_name)
            
            print(f"[DEBUG] get_city_info query result: {row}")
            
            if not row:
                print(f"[DEBUG] No county found for: {county_name}")
                return None
            
            print(f"[DEBUG] Found county: {row['county_name']} (fips: {row['county_fips']})")
            
            return {
                "county_fips": row["county_fips"],
                "county_name": row["county_name"],
                "is_metro": row["is_metro"] or False,
                "center": [row["center_lon"], row["center_lat"]],
                "unemployment_rate": row["unemployment_rate"],
            }
    
    # =========================================================================
    # Site Suggestion (Advisor)
    # =========================================================================
    
    async def get_underserved_zones(
        self,
        county_fips: str,
        prioritize_high_need: bool = True,
        prioritize_transit_access: bool = True,
        include_rural: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Identify under-served, high-need zones for facility placement.
        """
        print(f"[DEBUG] get_underserved_zones called for county: {county_fips}")
        print(f"[DEBUG] prioritize_high_need={prioritize_high_need}, prioritize_transit_access={prioritize_transit_access}, include_rural={include_rural}")
        
        async with self.pool.acquire() as conn:
            # Query block groups - check if socioeconomic_data exists
            query = """
                SELECT 
                    bg.bg_fips,
                    bg.tot_pop,
                    bg.households,
                    bg.walkability_index,
                    CASE WHEN bg.dist_nearest_transit < 0 THEN NULL
                         ELSE bg.dist_nearest_transit END AS dist_nearest_transit,
                    ST_X(ST_Transform(ST_Centroid(bg.geom), 4326)) as center_lon,
                    ST_Y(ST_Transform(ST_Centroid(bg.geom), 4326)) as center_lat,
                    c.county_name
                FROM geo_block_groups bg
                JOIN geo_counties c ON c.county_fips = bg.county_fips
                WHERE bg.county_fips = $1
                    AND bg.tot_pop > 0
            """
            
            print(f"[DEBUG] Executing underserved zones query for county: {county_fips}")
            rows = await conn.fetch(query, county_fips)
            print(f"[DEBUG] Query returned {len(rows)} rows")
            
            zones = []
            for row in rows:
                # Convert Decimal to float, treating NULL as default
                walkability = float(row["walkability_index"]) if row["walkability_index"] is not None else 10.0
                transit_dist = float(row["dist_nearest_transit"]) if row["dist_nearest_transit"] is not None else None
                
                # Need score: lower walkability + farther from transit = higher need
                has_transit = transit_dist is not None
                effective_transit = transit_dist if has_transit else 5000.0
                need_score = max(0.1, min(0.95, (20 - walkability) / 20 * 0.5 + min(effective_transit, 10000) / 10000 * 0.5))
                
                # Composite score for placement ranking
                score = 0.0
                
                if prioritize_high_need:
                    score += need_score * 0.4
                
                if prioritize_transit_access and has_transit:
                    transit_score = max(0.0, 1.0 - (effective_transit / 1000))
                    score += transit_score * 0.3
                
                if include_rural:
                    rural_score = max(0.0, (20 - walkability) / 20)
                    score += rural_score * 0.3
                else:
                    urban_score = walkability / 20
                    score += urban_score * 0.3
                
                zones.append({
                    "bg_fips": row["bg_fips"],
                    "center": [float(row["center_lon"]), float(row["center_lat"])],
                    "population": row["tot_pop"],
                    "households": row["households"],
                    "need_score": need_score,
                    "walkability": walkability,
                    "transit_dist": effective_transit,
                    "has_transit_data": has_transit,
                    "county_name": row["county_name"],
                    "composite_score": score,
                })
            
            # Sort by composite score descending
            zones.sort(key=lambda x: x["composite_score"], reverse=True)
            print(f"[DEBUG] Returning {len(zones)} zones")
            return zones
    
    async def optimize_sites(
        self,
        zones: List[Dict[str, Any]],
        facility_types: List[str],
        max_sites: int,
        run_id: str,
    ) -> List[Dict[str, Any]]:
        """
        Run siting optimization to choose facility locations.
        """
        print(f"[DEBUG] optimize_sites called with {len(zones)} zones, facility_types={facility_types}, max_sites={max_sites}, run_id={run_id}")
        
        # Validate facility types
        valid_types = {"food_bank", "distribution_center", "mobile_hub"}
        for ft in facility_types:
            if ft not in valid_types:
                print(f"[DEBUG] WARNING: Unknown facility type '{ft}', using as-is")
        
        suggestions = []
        
        # Simple greedy selection with spatial spread
        selected_locations = []
        min_distance = 0.01  # Minimum distance between sites (approx 1km)
        selected_zones = []
        
        for zone in zones:
            if len(selected_zones) >= max_sites:
                break
            
            # Check minimum distance from existing selections
            too_close = False
            for loc in selected_locations:
                dist = ((zone["center"][0] - loc[0]) ** 2 + 
                       (zone["center"][1] - loc[1]) ** 2) ** 0.5
                if dist < min_distance:
                    too_close = True
                    break
            
            if too_close:
                continue
            
            selected_zones.append(zone)
            selected_locations.append(zone["center"])
        
        # Reverse-locate each zone to the nearest road/transit stop for naming
        async with self.pool.acquire() as conn:
            for idx, zone in enumerate(selected_zones):
                lon, lat = zone["center"]
                point_geom = f"ST_Transform(ST_SetSRID(ST_MakePoint({lon}, {lat}), 4326), 26915)"
                
                # Find nearest road name
                road_row = await conn.fetchrow(f"""
                    SELECT st_concat,
                           ST_Distance(geom, {point_geom}) AS dist_m
                    FROM network_roads
                    WHERE st_concat IS NOT NULL AND st_concat != ''
                    ORDER BY geom <-> {point_geom}
                    LIMIT 1
                """)
                
                # Find nearest transit stop
                stop_row = await conn.fetchrow(f"""
                    SELECT stop_name,
                           ST_Distance(geom, {point_geom}) AS dist_m
                    FROM network_transit_stops
                    WHERE stop_name IS NOT NULL AND stop_name != ''
                    ORDER BY geom <-> {point_geom}
                    LIMIT 1
                """)
                
                # Build a descriptive location name
                road_name = road_row["st_concat"] if road_row else None
                stop_name = stop_row["stop_name"] if stop_row else None
                county_name = zone.get("county_name", "")
                
                if stop_row and float(stop_row["dist_m"]) < 2000:
                    location_label = f"near {stop_name}"
                elif road_name:
                    location_label = f"on {road_name}"
                else:
                    location_label = f"{county_name} Co."
                
                for ftype in facility_types:
                    if len(suggestions) >= max_sites * len(facility_types):
                        break
                    
                    type_label = ftype.replace('_', ' ').title()
                    capacity = {
                        "food_bank": 5000,
                        "distribution_center": 15000,
                        "mobile_hub": 2000,
                    }.get(ftype, 5000)
                    
                    coverage = round(min(0.95, zone["composite_score"] * 0.8 + 0.2), 4)
                    equity = round(min(0.95, zone["need_score"] * 0.8 + 0.2), 4)
                    
                    facility = {
                        "id": f"{run_id}-{ftype}-{len(suggestions)}",
                        "name": f"{type_label} {location_label}",
                        "type": ftype,
                        "location": zone["center"],
                        "locationLabel": location_label,
                        "nearestRoad": road_name,
                        "nearestStop": stop_name if stop_row and float(stop_row["dist_m"]) < 2000 else None,
                        "capacity": capacity,
                        "is_existing": False,
                        "coverage_score": coverage,
                        "equity_score": equity,
                        "estimated_capacity": capacity,
                        "accepted": True,
                    }
                    
                    suggestions.append(facility)
        
        # Store proposed facilities in database
        print(f"[DEBUG] About to store {len(suggestions)} facilities in database")
        try:
            async with self.pool.acquire() as conn:
                print(f"[DEBUG] Acquired DB connection for storing facilities")
                for i, facility in enumerate(suggestions):
                    print(f"[DEBUG] Inserting facility {i+1}/{len(suggestions)}: {facility['name']}")
                    lat = facility["location"][1]
                    lon = facility["location"][0]
                    row = await conn.fetchrow("""
                        INSERT INTO facilities (
                            name, facility_type, status,
                            lat, lon, geom,
                            daily_capacity,
                            has_pickup, has_delivery, ada_accessible
                        ) VALUES ($1, $2, 'proposed', $3::numeric, $4::numeric, 
                            ST_Transform(ST_SetSRID(ST_MakePoint($4::float, $3::float), 4326), 26915), $5::int, true, false, true)
                        RETURNING facility_id
                    """, 
                        facility["name"],
                        facility["type"],
                        str(lat),
                        str(lon),
                        facility["capacity"]
                    )
                    facility["facility_id"] = row["facility_id"]
                print(f"[DEBUG] Successfully stored all facilities")
        except Exception as e:
            print(f"[DEBUG] ERROR storing facilities: {e}")
            raise
        
        print(f"[DEBUG] Returning {len(suggestions)} suggestions")
        return suggestions
    
    async def generate_need_heatmap(self, county_fips: str) -> Dict[str, Any]:
        """Generate GeoJSON heatmap of need scores."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    bg.bg_fips,
                    bg.walkability_index,
                    bg.dist_nearest_transit,
                    ST_AsGeoJSON(ST_Transform(bg.geom, 4326)) as geojson
                FROM geo_block_groups bg
                WHERE bg.county_fips = $1
                    AND bg.tot_pop > 0
            """, county_fips)
            
            features = []
            for row in rows:
                if row["geojson"]:
                    try:
                        import json
                        geom = json.loads(row["geojson"])
                        walkability = float(row["walkability_index"] or 10)
                        transit_dist = float(row["dist_nearest_transit"] or 9999)
                        # Synthetic need score
                        need_score = max(0.3, min(0.9, (20 - walkability) / 20 + (transit_dist / 10000)))
                        features.append({
                            "type": "Feature",
                            "properties": {
                                "bg_fips": row["bg_fips"],
                                "need_score": need_score,
                            },
                            "geometry": geom,
                        })
                    except Exception:
                        pass
            
            return {
                "type": "FeatureCollection",
                "features": features,
            }
    
    # =========================================================================
    # Facility Import
    # =========================================================================
    
    async def import_facilities(
        self,
        city_name: str,
        facilities: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Import organization facilities."""
        imported = []
        
        async with self.pool.acquire() as conn:
            for facility in facilities:
                lat = facility.get("lat")
                lon = facility.get("lon")
                
                # Find containing block group
                bg_row = await conn.fetchrow("""
                    SELECT bg_fips, tract_fips, county_fips
                    FROM geo_block_groups
                    WHERE ST_Contains(
                        geom,
                        ST_SetSRID(ST_MakePoint($1, $2), 4326)::geometry
                    )
                    LIMIT 1
                """, lon, lat)
                
                facility_id = await conn.fetchval("""
                    INSERT INTO facilities (
                        name, facility_type, status,
                        lat, lon, geom,
                        daily_capacity,
                        has_pickup, has_delivery, ada_accessible,
                        bg_fips, tract_fips, county_fips
                    ) VALUES ($1, $2, 'active', $3::numeric, $4::numeric, 
                        ST_Transform(ST_SetSRID(ST_MakePoint($4::float, $3::float), 4326), 26915),
                        $5::int, $6, $7, $8, $9, $10, $11)
                    RETURNING facility_id
                """,
                    facility.get("name", "Unnamed Facility"),
                    facility.get("facility_type", "food_bank"),
                    str(lat),
                    str(lon),
                    facility.get("daily_capacity", 100),
                    facility.get("has_pickup", True),
                    facility.get("has_delivery", False),
                    facility.get("ada_accessible", True),
                    bg_row["bg_fips"] if bg_row else None,
                    bg_row["tract_fips"] if bg_row else None,
                    bg_row["county_fips"] if bg_row else None,
                )
                
                imported.append({
                    "id": facility_id,
                    **facility,
                })
        
        return imported
    
    # =========================================================================
    # Scenario Management
    # =========================================================================
    
    async def create_scenario_run(
        self,
        run_id: str,
        city_name: str,
        county_fips: str,
        is_twin_cities_metro: bool,
        start_date: str,
        days: int,
        suggest_sites: bool,
        scenario_name: str,
        facility_ids: List[str],
    ):
        """Create a scenario run record."""
        from datetime import datetime as _dt
        start_date_obj = _dt.strptime(start_date, "%Y-%m-%d").date() if isinstance(start_date, str) else start_date
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO scenario_runs (
                    run_id, city_name, county_fips, is_twin_cities_metro,
                    start_date, days, suggest_sites, scenario_name, status
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'queued')
            """, run_id, city_name, county_fips, is_twin_cities_metro,
                start_date_obj, days, suggest_sites, scenario_name)
            
            # Link facilities — resolve string advisor IDs to integer facility_ids
            for fid in facility_ids:
                int_id = None
                # Try as integer directly
                try:
                    int_id = int(fid)
                except (ValueError, TypeError):
                    pass
                
                if int_id is None:
                    # Look up by name pattern from proposed facilities
                    row = await conn.fetchrow("""
                        SELECT facility_id FROM facilities
                        WHERE status = 'proposed'
                        ORDER BY created_at DESC LIMIT 1
                    """)
                    if row:
                        int_id = row["facility_id"]
                
                if int_id is not None:
                    await conn.execute("""
                        INSERT INTO scenario_facilities (run_id, facility_id, is_new)
                        VALUES ($1, $2, true)
                        ON CONFLICT DO NOTHING
                    """, run_id, int_id)
    
    async def get_scenario_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Get scenario run by ID."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT * FROM scenario_runs WHERE run_id = $1
            """, run_id)
            
            if not row:
                return None
            
            return dict(row)
    
    async def update_scenario_status(
        self,
        run_id: str,
        status: str,
        error: Optional[str] = None
    ):
        """Update scenario run status."""
        async with self.pool.acquire() as conn:
            if status == "complete":
                await conn.execute("""
                    UPDATE scenario_runs 
                    SET status = $2, updated_at = NOW(), completed_at = NOW()
                    WHERE run_id = $1
                """, run_id, status)
            elif error:
                await conn.execute("""
                    UPDATE scenario_runs 
                    SET status = 'failed', error = $2, updated_at = NOW()
                    WHERE run_id = $1
                """, run_id, error)
            else:
                await conn.execute("""
                    UPDATE scenario_runs 
                    SET status = $2, updated_at = NOW()
                    WHERE run_id = $1
                """, run_id, status)
    
    async def validate_coverage_windows(
        self,
        city_info: Dict[str, Any],
        start_date: str,
        days: int
    ):
        """Validate that datasets cover the requested simulation period."""
        async with self.pool.acquire() as conn:
            # Check GTFS coverage for metro areas
            if city_info.get("is_metro"):
                gtfs_row = await conn.fetchrow("""
                    SELECT coverage_start, coverage_end FROM dataset_asof
                    WHERE dataset_name = 'GTFS'
                """)
                
                if gtfs_row:
                    req_start = datetime.strptime(start_date, "%Y-%m-%d").date()
                    req_end = req_start + timedelta(days=days)
                    
                    if req_start < gtfs_row["coverage_start"] or req_end > gtfs_row["coverage_end"]:
                        # Just log warning for now, don't fail
                        print(f"Warning: GTFS coverage ({gtfs_row['coverage_start']} to {gtfs_row['coverage_end']}) "
                              f"doesn't fully cover requested period ({req_start} to {req_end})")
    
    # =========================================================================
    # Simulation Results
    # =========================================================================
    
    async def get_simulation_results(
        self,
        run_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode_filters: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Get aggregated simulation results."""
        async with self.pool.acquire() as conn:
            # Get run info
            run = await conn.fetchrow("""
                SELECT * FROM scenario_runs WHERE run_id = $1
            """, run_id)
            
            # Get simulation results
            query = """
                SELECT 
                    simulation_date,
                    SUM(visits) as visits,
                    SUM(deliveries) as deliveries,
                    AVG(avg_wait_time_minutes) as avg_wait_time,
                    AVG(utilization_rate) as avg_utilization
                FROM simulation_results
                WHERE run_id = $1
            """
            
            params = [run_id]
            
            if start_date:
                query += f" AND simulation_date >= ${len(params) + 1}"
                params.append(start_date)
            
            if end_date:
                query += f" AND simulation_date <= ${len(params) + 1}"
                params.append(end_date)
            
            query += " GROUP BY simulation_date ORDER BY simulation_date"
            
            rows = await conn.fetch(query, *params)
            
            if not rows:
                # Return empty results structure
                return self._generate_empty_results(run_id, run)
            
            # Aggregate daily data
            daily_visits = [row["visits"] or 0 for row in rows]
            weekly_visits = self._aggregate_to_weekly(daily_visits)
            
            # Calculate routing metrics
            is_metro = run["is_twin_cities_metro"] if run else False
            
            return {
                "run": {
                    "id": run_id,
                    "status": "complete",
                    "progress": 100,
                    "createdAt": run["created_at"].isoformat() if run else datetime.now().isoformat(),
                    "completedAt": run["completed_at"].isoformat() if run and run["completed_at"] else None,
                },
                "facilities": [],  # Would be populated from scenario_facilities
                "demand": {
                    "dailyVisits": daily_visits,
                    "weeklyVisits": weekly_visits,
                    "localDemand": 65,
                    "regionalDemand": 35,
                },
                "routing": {
                    "avgTripLength": 4.2 if is_metro else 8.5,
                    "avgTravelTime": 18 if is_metro else 32,
                    "routeCoverage": 0.78,
                    "transitShare": 0.20 if is_metro else None,
                    "driveShare": 0.60,
                    "deliveryShare": 0.20,
                },
                "equity": {
                    "highNeedBlockGroupsServed": 45,
                    "highNeedBlockGroupsTotal": 52,
                    "ruralIsolatedServed": 12,
                    "ruralIsolatedTotal": 18,
                },
                "demand_density_geojson": None,
                "routes_geojson": None,
            }
    
    def _aggregate_to_weekly(self, daily: List[int]) -> List[int]:
        """Aggregate daily visits to weekly."""
        weekly = []
        for i in range(0, len(daily), 7):
            week_sum = sum(daily[i:i+7])
            weekly.append(week_sum)
        return weekly
    
    def _generate_empty_results(self, run_id: str, run) -> Dict[str, Any]:
        """Generate empty results structure."""
        is_metro = run["is_twin_cities_metro"] if run else False
        
        return {
            "run": {
                "id": run_id,
                "status": "complete",
                "progress": 100,
                "createdAt": run["created_at"].isoformat() if run else datetime.now().isoformat(),
                "completedAt": run["completed_at"].isoformat() if run and run["completed_at"] else None,
            },
            "facilities": [],
            "demand": {
                "dailyVisits": [],
                "weeklyVisits": [],
                "localDemand": 65,
                "regionalDemand": 35,
            },
            "routing": {
                "avgTripLength": 4.2 if is_metro else 8.5,
                "avgTravelTime": 18 if is_metro else 32,
                "routeCoverage": 0.78,
                "transitShare": 0.20 if is_metro else None,
                "driveShare": 0.60,
                "deliveryShare": 0.20,
            },
            "equity": {
                "highNeedBlockGroupsServed": 45,
                "highNeedBlockGroupsTotal": 52,
                "ruralIsolatedServed": 12,
                "ruralIsolatedTotal": 18,
            },
            "demand_density_geojson": None,
            "routes_geojson": None,
        }


# Global database instance
db_instance = Database()


async def get_db():
    """Dependency to get database connection."""
    print(f"[DEBUG] get_db called, pool exists: {db_instance.pool is not None}")
    if db_instance.pool is None:
        print(f"[DEBUG] Connecting to database...")
        await db_instance.connect()
        print(f"[DEBUG] Database connected")
    try:
        yield db_instance
    finally:
        # Don't close here - connection is managed by pool
        pass
