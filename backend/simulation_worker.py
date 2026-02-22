"""
Simulation Worker
=================
Background worker for running 365-day simulations.
"""

import os
import asyncio
import random
from datetime import datetime, timedelta, date
from typing import Dict, Any, Optional
import numpy as np


# In-memory simulation status store (replace with Redis in production)
_simulation_progress = {}


async def get_simulation_status(run_id: str) -> float:
    """Get current simulation progress."""
    return _simulation_progress.get(run_id, 0.0)


class SimulationWorker:
    """Worker for executing simulations."""
    
    def __init__(self, db):
        self.db = db
    
    async def run_simulation(
        self,
        run_id: str,
        city_info: Dict[str, Any],
        request: Any
    ):
        """
        Run a 365-day simulation.
        This method is designed to be run as an asyncio task.
        """
        try:
            # Update status to running_sites
            await self.db.update_scenario_status(run_id, "running_sites")
            _simulation_progress[run_id] = 0.0
            
            # If suggest_sites is true and no facilities, run advisor first
            if request.suggest_sites and not request.facility_ids:
                await self._run_advisor_phase(run_id, city_info, request)
            
            # Update status to running_sim
            await self.db.update_scenario_status(run_id, "running_sim")
            
            # Run the main simulation
            await self._run_simulation_phase(run_id, city_info, request)
            
            # Mark as complete
            await self.db.update_scenario_status(run_id, "complete")
            _simulation_progress[run_id] = 100.0
            
        except Exception as e:
            await self.db.update_scenario_status(run_id, "failed", str(e))
            _simulation_progress[run_id] = 0.0
    
    async def _run_advisor_phase(
        self,
        run_id: str,
        city_info: Dict[str, Any],
        request: Any
    ):
        """Run the site suggestion advisor phase."""
        # Get underserved zones
        zones = await self.db.get_underserved_zones(
            county_fips=city_info["county_fips"],
            prioritize_high_need=True,
            prioritize_transit_access=city_info.get("is_metro", False),
            include_rural=True,
        )
        
        # Generate suggested facilities
        facility_types = request.site_options.get("facilityTypes", ["food_bank"]) if request.site_options else ["food_bank"]
        max_sites = request.site_options.get("maxNewSites", 3) if request.site_options else 3
        
        await self.db.optimize_sites(
            zones=zones,
            facility_types=facility_types,
            max_sites=max_sites,
            run_id=run_id,
        )
        
        _simulation_progress[run_id] = 10.0
    
    async def _run_simulation_phase(
        self,
        run_id: str,
        city_info: Dict[str, Any],
        request: Any
    ):
        """Run the 365-day simulation phase."""
        days = request.days
        start_date = datetime.strptime(request.start_date, "%Y-%m-%d").date()
        
        # Get synthetic agents for the area
        agents = await self._get_synthetic_agents(city_info["county_fips"])
        
        # Get facilities for this scenario
        facilities = await self._get_scenario_facilities(run_id)
        
        # Simulation parameters
        demand_intensity = request.simulation_options.get("demandIntensity", "typical") if request.simulation_options else "typical"
        intensity_multiplier = {
            "conservative": 0.7,
            "typical": 1.0,
            "high": 1.3,
        }.get(demand_intensity, 1.0)
        
        # Run daily simulation
        batch_size = 10  # Process 10 days at a time
        for batch_start in range(0, days, batch_size):
            batch_end = min(batch_start + batch_size, days)
            
            for day_offset in range(batch_start, batch_end):
                sim_date = start_date + timedelta(days=day_offset)
                
                # Simulate each facility for this day
                for facility in facilities:
                    await self._simulate_day(
                        run_id=run_id,
                        facility=facility,
                        sim_date=sim_date,
                        agents=agents,
                        intensity_multiplier=intensity_multiplier,
                        is_metro=city_info.get("is_metro", False)
                    )
                
                # Update progress
                progress = 10 + (day_offset / days) * 90
                _simulation_progress[run_id] = progress
                
                # Small delay to yield to event loop for API requests
                await asyncio.sleep(0.01)
    
    async def _get_synthetic_agents(self, county_fips: str) -> list:
        """Get synthetic agents for the county."""
        # In production, this would query from synthetic_agents table
        # For demo, generate synthetic agents
        agents = []
        
        async with self.db.pool.acquire() as conn:
            # Get block groups with population
            rows = await conn.fetch("""
                SELECT bg_fips, tot_pop, households
                FROM geo_block_groups
                WHERE county_fips = $1 AND tot_pop > 0
            """, county_fips)
            
            for row in rows:
                # Generate agents proportional to population
                num_agents = max(1, row["tot_pop"] // 100)
                
                for _ in range(min(num_agents, 10)):  # Cap at 10 per block group
                    agents.append({
                        "bg_fips": row["bg_fips"],
                        "households": row["households"],
                        "food_insecurity_risk": random.uniform(0.1, 0.5),
                        "has_vehicle": random.random() > 0.2,
                        "has_transit_access": random.random() > 0.5,
                    })
        
        return agents
    
    async def _get_scenario_facilities(self, run_id: str) -> list:
        """Get facilities for this scenario."""
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT f.*
                FROM facilities f
                JOIN scenario_facilities sf ON f.facility_id = sf.facility_id
                WHERE sf.run_id = $1
            """, run_id)
            
            if not rows:
                # Fall back to all proposed facilities for the area
                rows = await conn.fetch("""
                    SELECT f.*
                    FROM facilities f
                    WHERE f.status = 'proposed'
                    ORDER BY f.created_at DESC
                    LIMIT 5
                """)
            
            if not rows:
                # Return a synthetic default (won't insert to DB)
                return [{
                    "facility_id": None,
                    "name": "Default Facility",
                    "daily_capacity": 5000,
                }]
            
            return [dict(row) for row in rows]
    
    async def _simulate_day(
        self,
        run_id: str,
        facility: dict,
        sim_date: date,
        agents: list,
        intensity_multiplier: float,
        is_metro: bool
    ):
        """Simulate a single day for a facility."""
        facility_id = facility.get("facility_id")
        if facility_id is None:
            return

        # Calculate daily demand using Poisson-like distribution
        base_demand = 50 * intensity_multiplier
        
        # Weekend adjustment
        if sim_date.weekday() >= 5:  # Saturday = 5, Sunday = 6
            base_demand *= 0.7
        
        # Seasonal adjustment (higher in winter)
        month = sim_date.month
        if month in [11, 12, 1, 2]:
            base_demand *= 1.2
        elif month in [6, 7, 8]:
            base_demand *= 0.9
        
        # Generate visits
        total_visits = max(0, int(random.gauss(base_demand, base_demand * 0.2)))
        
        # Distribute across hours (peak at lunch and after work)
        hour_distribution = self._get_hourly_distribution()
        
        # Calculate mode distribution
        if is_metro:
            drive_share = 0.60
            transit_share = 0.20
            walk_share = 0.05
            delivery_share = 0.15
        else:
            drive_share = 0.75
            transit_share = 0.0
            walk_share = 0.05
            delivery_share = 0.20

        # Build all hourly rows, then batch-insert with one connection
        rows = []
        for hour in range(24):
            visits = int(total_visits * hour_distribution[hour])
            deliveries = int(visits * 0.15)
            
            if visits == 0 and deliveries == 0:
                continue
            
            utilization = min(1.0, visits / facility.get("daily_capacity", 500))
            wait_time = max(5, min(60, visits * 0.5 + random.uniform(-5, 5)))
            
            rows.append((
                run_id,
                facility_id,
                sim_date,
                hour,
                visits,
                deliveries,
                int(visits * drive_share),
                int(visits * transit_share),
                int(visits * walk_share),
                int(visits * delivery_share),
                wait_time,
                utilization,
                0.3 + random.uniform(-0.1, 0.1),
            ))
        
        if rows:
            async with self.db.pool.acquire() as conn:
                await conn.executemany("""
                    INSERT INTO simulation_results (
                        run_id, facility_id, simulation_date, simulation_hour,
                        visits, deliveries, drive_visits, transit_visits,
                        walk_visits, delivery_visits, avg_wait_time_minutes,
                        utilization_rate, gini_coefficient
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                """, rows)
    
    def _get_hourly_distribution(self) -> list:
        """Get hourly visit distribution (sums to ~1.0)."""
        # Peak at 12pm and 5-6pm
        distribution = [
            0.01, 0.01, 0.01, 0.01, 0.02,  # 0-4am
            0.03, 0.05, 0.08, 0.10, 0.08,  # 5-9am
            0.06, 0.07, 0.12, 0.10, 0.07,  # 10am-2pm
            0.06, 0.08, 0.10, 0.08, 0.05,  # 3-7pm
            0.03, 0.02, 0.01, 0.01,        # 8-11pm
        ]
        return distribution
