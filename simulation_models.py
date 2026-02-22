"""
Simulation Models - Demand/Need Computation
============================================

This module provides simulation models for 2025 historical and 2026+ forward scenarios.

Key differences by scenario:
- 2025 historical: Uses time-varying LAUS unemployment data (monthly periods)
- 2026+ forward: Uses static 2025 unemployment snapshot (unemployment_rate_2025)
                 or omits unemployment entirely; focuses on GTFS + weather dynamics

Usage:
    from simulation_models import ZoneNeedCalculator, SimulationContext
    
    # Create context for 2026+ forward scenario
    context = SimulationContext.for_forward_2026(db_engine)
    
    # Compute need for a block group
    calculator = ZoneNeedCalculator(context)
    need_score = calculator.compute_zone_need("270530001001")
"""

from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
import os

import pandas as pd
from sqlalchemy import create_engine, text, Engine


# =============================================================================
# Scenario Types and Configuration
# =============================================================================

class ScenarioType(Enum):
    """Supported scenario types."""
    HISTORICAL_2025 = "historical_2025"
    FORWARD_2026 = "forward_2026"


@dataclass
class SimulationContext:
    """
    Context object that encapsulates scenario configuration and data access.
    
    This is the primary interface for models to access data in a scenario-aware way.
    """
    scenario_type: ScenarioType
    simulation_start: date
    simulation_end: date
    engine: Engine
    
    # Cached data
    _socioeconomic_cache: Optional[pd.DataFrame] = field(default=None, repr=False)
    _county_cache: Optional[pd.DataFrame] = field(default=None, repr=False)
    _laus_cache: Optional[pd.DataFrame] = field(default=None, repr=False)
    
    @classmethod
    def for_historical_2025(
        cls,
        engine: Engine,
        simulation_start: date,
        simulation_end: date
    ) -> "SimulationContext":
        """Create context for 2025 historical scenario."""
        return cls(
            scenario_type=ScenarioType.HISTORICAL_2025,
            simulation_start=simulation_start,
            simulation_end=simulation_end,
            engine=engine
        )
    
    @classmethod
    def for_forward_2026(
        cls,
        engine: Engine,
        simulation_start: date,
        simulation_end: date
    ) -> "SimulationContext":
        """Create context for 2026+ forward scenario."""
        return cls(
            scenario_type=ScenarioType.FORWARD_2026,
            simulation_start=simulation_start,
            simulation_end=simulation_end,
            engine=engine
        )
    
    @property
    def uses_time_varying_unemployment(self) -> bool:
        """Check if this scenario uses time-varying unemployment data."""
        return self.scenario_type == ScenarioType.HISTORICAL_2025
    
    @property
    def uses_static_unemployment(self) -> bool:
        """Check if this scenario uses static 2025 unemployment snapshot."""
        return self.scenario_type == ScenarioType.FORWARD_2026
    
    def get_socioeconomic_data(self, bg_fips: Optional[str] = None) -> pd.DataFrame:
        """
        Get socioeconomic data for block group(s).
        
        Args:
            bg_fips: Block group FIPS (optional, if None returns all)
            
        Returns:
            DataFrame with socioeconomic data
        """
        if self._socioeconomic_cache is None:
            query = "SELECT * FROM socioeconomic_data WHERE geoid_type = 'block_group'"
            self._socioeconomic_cache = pd.read_sql(query, self.engine)
        
        if bg_fips:
            result = self._socioeconomic_cache[
                self._socioeconomic_cache["geoid"] == bg_fips
            ]
            return result
        return self._socioeconomic_cache
    
    def get_county_data(self, county_fips: Optional[str] = None) -> pd.DataFrame:
        """
        Get county data including unemployment information.
        
        For 2026+ scenarios, uses unemployment_rate_2025 as static snapshot.
        
        Args:
            county_fips: County FIPS (optional, if None returns all)
            
        Returns:
            DataFrame with county data
        """
        if self._county_cache is None:
            query = """
                SELECT 
                    county_fips,
                    county_name,
                    unemployment_rate,
                    unemployment_rate_2025,
                    labor_force,
                    is_metro
                FROM geo_counties
            """
            self._county_cache = pd.read_sql(query, self.engine)
        
        if county_fips:
            result = self._county_cache[
                self._county_cache["county_fips"] == county_fips
            ]
            return result
        return self._county_cache
    
    def get_laus_for_date(self, query_date: date) -> pd.DataFrame:
        """
        Get LAUS unemployment data for a specific date.
        
        Only valid for 2025 historical scenarios.
        
        Args:
            query_date: Date to get unemployment data for
            
        Returns:
            DataFrame with LAUS data by county
        """
        if not self.uses_time_varying_unemployment:
            raise ValueError(
                "Time-varying LAUS data is only available for HISTORICAL_2025 scenarios. "
                "Use get_static_unemployment() for 2026+ scenarios."
            )
        
        query = text("""
            SELECT 
                county_fips,
                period_label,
                unemployment_rate,
                labor_force,
                employed,
                unemployed
            FROM laus_county
            WHERE period_start_date <= :query_date
              AND period_end_date >= :query_date
        """)
        
        return pd.read_sql(query, self.engine, params={"query_date": query_date})
    
    def get_static_unemployment(self) -> pd.DataFrame:
        """
        Get static 2025 unemployment snapshot.
        
        Returns unemployment_rate_2025 from geo_counties.
        
        Returns:
            DataFrame with county_fips and unemployment_rate_2025
        """
        counties = self.get_county_data()
        return counties[["county_fips", "county_name", "unemployment_rate_2025"]].copy()
    
    def clear_cache(self):
        """Clear all cached data."""
        self._socioeconomic_cache = None
        self._county_cache = None
        self._laus_cache = None


# =============================================================================
# Need Computation Models
# =============================================================================

@dataclass
class NeedComponents:
    """Components of a zone need calculation."""
    base_need_score: float
    unemployment_multiplier: float = 1.0
    transit_access_factor: float = 1.0
    weather_impact_factor: float = 1.0
    final_need_score: float = 0.0
    
    def to_dict(self) -> Dict[str, float]:
        """Convert to dictionary."""
        return {
            "base_need_score": self.base_need_score,
            "unemployment_multiplier": self.unemployment_multiplier,
            "transit_access_factor": self.transit_access_factor,
            "weather_impact_factor": self.weather_impact_factor,
            "final_need_score": self.final_need_score,
        }


class ZoneNeedCalculator:
    """
    Calculator for zone-level need scores.
    
    Handles scenario-specific logic for unemployment treatment:
    - 2025 historical: Uses monthly LAUS time series
    - 2026+ forward: Uses static unemployment_rate_2025 or omits
    """
    
    def __init__(self, context: SimulationContext):
        self.context = context
    
    def _get_base_need_score(self, bg_fips: str) -> float:
        """Get base need score from socioeconomic_data table."""
        socio = self.context.get_socioeconomic_data(bg_fips)
        if socio.empty:
            return 0.0
        
        # need_score is a generated column in the database
        # It combines: poverty (35%) + rent burden (25%) + no vehicle (25%) + food insecurity (15%)
        return float(socio.iloc[0].get("need_score", 0) or 0)
    
    def _get_county_fips_for_bg(self, bg_fips: str) -> Optional[str]:
        """Extract county FIPS from block group FIPS."""
        if len(bg_fips) >= 5:
            return bg_fips[:5]
        return None
    
    def _compute_unemployment_multiplier(
        self,
        bg_fips: str,
        sim_date: Optional[date] = None
    ) -> float:
        """
        Compute unemployment multiplier for need calculation.
        
        For 2025 historical: Looks up LAUS for the specific date
        For 2026+ forward: Uses static unemployment_rate_2025
        
        Args:
            bg_fips: Block group FIPS
            sim_date: Simulation date (required for 2025 historical)
            
        Returns:
            Unemployment multiplier (around 1.0 baseline)
        """
        county_fips = self._get_county_fips_for_bg(bg_fips)
        if not county_fips:
            return 1.0
        
        unemployment_rate: Optional[float] = None
        
        if self.context.uses_time_varying_unemployment:
            # 2025 historical: Use LAUS time series
            if sim_date is None:
                raise ValueError("sim_date is required for 2025 historical unemployment lookup")
            
            laus = self.context.get_laus_for_date(sim_date)
            county_laus = laus[laus["county_fips"] == county_fips]
            
            if not county_laus.empty:
                unemployment_rate = county_laus.iloc[0].get("unemployment_rate")
        
        else:
            # 2026+ forward: Use static 2025 snapshot
            counties = self.context.get_county_data(county_fips)
            if not counties.empty:
                unemployment_rate = counties.iloc[0].get("unemployment_rate_2025")
        
        if unemployment_rate is None or pd.isna(unemployment_rate):
            return 1.0
        
        # Convert unemployment rate to modest multiplier
        # Example: 5% unemployment -> 1.005x multiplier (very small effect)
        # This ensures unemployment influences but doesn't dominate the need score
        return 1.0 + (float(unemployment_rate) / 1000.0)
    
    def compute_zone_need(
        self,
        bg_fips: str,
        sim_date: Optional[date] = None,
        include_unemployment: bool = True,
        include_transit: bool = True,
        include_weather: bool = True
    ) -> NeedComponents:
        """
        Compute composite need score for a zone (block group).
        
        This is the main entry point for zone-level need calculation.
        
        Args:
            bg_fips: Block group FIPS code (12-digit GEOID)
            sim_date: Simulation date (required for 2025 historical scenarios)
            include_unemployment: Whether to include unemployment factor
            include_transit: Whether to include transit access factor
            include_weather: Whether to include weather impact factor
            
        Returns:
            NeedComponents with breakdown of calculation
            
        Example:
            >>> context = SimulationContext.for_forward_2026(engine, date(2026, 3, 1), date(2026, 3, 31))
            >>> calculator = ZoneNeedCalculator(context)
            >>> need = calculator.compute_zone_need("270530001001")
            >>> print(f"Final need score: {need.final_need_score}")
            
            >>> # 2025 historical with date
            >>> context = SimulationContext.for_historical_2025(engine, date(2025, 6, 1), date(2025, 6, 30))
            >>> need = calculator.compute_zone_need("270530001001", sim_date=date(2025, 6, 15))
        """
        # Get base need score from socioeconomic composite
        base_need = self._get_base_need_score(bg_fips)
        
        # Initialize components
        components = NeedComponents(base_need_score=base_need)
        
        # Apply unemployment multiplier if requested
        if include_unemployment:
            components.unemployment_multiplier = self._compute_unemployment_multiplier(
                bg_fips, sim_date
            )
        else:
            components.unemployment_multiplier = 1.0
        
        # Transit access factor (could be enhanced with GTFS data for 2026+)
        if include_transit:
            components.transit_access_factor = self._compute_transit_factor(bg_fips)
        else:
            components.transit_access_factor = 1.0
        
        # Weather impact factor (placeholder for future weather integration)
        if include_weather:
            components.weather_impact_factor = self._compute_weather_factor(sim_date)
        else:
            components.weather_impact_factor = 1.0
        
        # Calculate final need score
        # Note: Each factor multiplies, but values are close to 1.0 for subtle effects
        components.final_need_score = (
            base_need *
            components.unemployment_multiplier *
            components.transit_access_factor *
            components.weather_impact_factor
        )
        
        return components
    
    def _compute_transit_factor(self, bg_fips: str) -> float:
        """
        Compute transit access factor.
        
        For 2026+ scenarios, this could be enhanced with actual GTFS service data.
        Currently uses Smart Location Database distance to nearest transit.
        
        Args:
            bg_fips: Block group FIPS
            
        Returns:
            Transit factor (slightly above 1.0 for poor transit access)
        """
        # Query Smart Location Database for transit distance
        query = text("""
            SELECT dist_nearest_transit, jobs_transit_45
            FROM geo_block_groups
            WHERE bg_fips = :bg_fips
        """)
        
        result = pd.read_sql(query, self.context.engine, params={"bg_fips": bg_fips})
        
        if result.empty:
            return 1.0
        
        dist_transit = result.iloc[0].get("dist_nearest_transit")
        jobs_transit = result.iloc[0].get("jobs_transit_45")
        
        if pd.isna(dist_transit):
            return 1.0
        
        # Poor transit access (high distance) slightly increases need
        # Distance is in meters; > 800m (0.5 mile) is considered poor access
        if dist_transit > 800:
            return 1.0 + min((dist_transit - 800) / 10000, 0.1)  # Cap at 1.10
        
        return 1.0
    
    def _compute_weather_factor(self, sim_date: Optional[date]) -> float:
        """
        Compute weather impact factor.
        
        Placeholder for weather integration. Could use weather_daily table
        for actual weather conditions on sim_date.
        
        Args:
            sim_date: Simulation date
            
        Returns:
            Weather factor (1.0 = neutral)
        """
        # TODO: Integrate with weather_daily table when implementing
        # severe weather impacts on accessibility
        return 1.0
    
    def compute_zones_batch(
        self,
        bg_fips_list: List[str],
        sim_date: Optional[date] = None,
        **kwargs
    ) -> pd.DataFrame:
        """
        Compute need scores for multiple zones in batch.
        
        Args:
            bg_fips_list: List of block group FIPS codes
            sim_date: Simulation date (required for 2025 historical)
            **kwargs: Additional arguments passed to compute_zone_need
            
        Returns:
            DataFrame with columns: bg_fips, base_need_score, unemployment_multiplier, etc.
        """
        results = []
        for bg_fips in bg_fips_list:
            components = self.compute_zone_need(bg_fips, sim_date, **kwargs)
            row = {"bg_fips": bg_fips, **components.to_dict()}
            results.append(row)
        
        return pd.DataFrame(results)


# =============================================================================
# Simulation Runner
# =============================================================================

class SimulationRunner:
    """
    High-level simulation runner that orchestrates 2025 historical or 2026+ forward scenarios.
    """
    
    def __init__(
        self,
        context: SimulationContext,
        need_calculator: Optional[ZoneNeedCalculator] = None
    ):
        self.context = context
        self.need_calculator = need_calculator or ZoneNeedCalculator(context)
    
    def run_daily_simulation(
        self,
        bg_fips_list: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        Run simulation for each day in the simulation window.
        
        For 2025 historical: Uses daily LAUS lookup
        For 2026+ forward: Uses static unemployment (computed once)
        
        Args:
            bg_fips_list: List of block groups to simulate (None = all)
            
        Returns:
            DataFrame with daily need scores
        """
        if bg_fips_list is None:
            # Get all block groups
            result = pd.read_sql(
                "SELECT bg_fips FROM geo_block_groups",
                self.context.engine
            )
            bg_fips_list = result["bg_fips"].tolist()
        
        results = []
        
        current_date = self.context.simulation_start
        while current_date <= self.context.simulation_end:
            # For 2026+ forward, we could skip daily computation if using static unemployment
            # But we keep daily iteration for GTFS/weather integration
            
            if self.context.uses_static_unemployment:
                # Static unemployment: compute once per zone, replicate for all dates
                if not results or results[-1]["date"] != current_date:
                    batch = self.need_calculator.compute_zones_batch(
                        bg_fips_list,
                        sim_date=None  # Static mode doesn't need date
                    )
                    batch["date"] = current_date
                    results.append(batch)
            else:
                # Time-varying: compute per date
                batch = self.need_calculator.compute_zones_batch(
                    bg_fips_list,
                    sim_date=current_date
                )
                batch["date"] = current_date
                results.append(batch)
            
            current_date = pd.Timestamp(current_date) + pd.Timedelta(days=1)
            current_date = current_date.date()
        
        return pd.concat(results, ignore_index=True) if results else pd.DataFrame()
    
    def get_scenario_summary(self) -> Dict[str, Any]:
        """Get summary of scenario configuration."""
        return {
            "scenario_type": self.context.scenario_type.value,
            "simulation_start": self.context.simulation_start.isoformat(),
            "simulation_end": self.context.simulation_end.isoformat(),
            "uses_time_varying_unemployment": self.context.uses_time_varying_unemployment,
            "uses_static_unemployment": self.context.uses_static_unemployment,
        }


# =============================================================================
# Utility Functions
# =============================================================================

def create_engine_from_env() -> Engine:
    """Create SQLAlchemy engine from environment variables."""
    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:password@localhost:5432/foodaccess"
    )
    return create_engine(db_url)


def compute_need_for_scenario(
    scenario_type: ScenarioType,
    start_date: date,
    end_date: date,
    bg_fips_list: Optional[List[str]] = None,
    engine: Optional[Engine] = None
) -> pd.DataFrame:
    """
    Convenience function to compute need scores for a complete scenario.
    
    Args:
        scenario_type: HISTORICAL_2025 or FORWARD_2026
        start_date: Simulation start date
        end_date: Simulation end date
        bg_fips_list: List of block groups (None = all)
        engine: Database engine (None = create from env)
        
    Returns:
        DataFrame with daily need scores by zone
    """
    if engine is None:
        engine = create_engine_from_env()
    
    if scenario_type == ScenarioType.HISTORICAL_2025:
        context = SimulationContext.for_historical_2025(engine, start_date, end_date)
    else:
        context = SimulationContext.for_forward_2026(engine, start_date, end_date)
    
    runner = SimulationRunner(context)
    return runner.run_daily_simulation(bg_fips_list)


# =============================================================================
# Command-line interface
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Simulation models")
    parser.add_argument(
        "--scenario",
        choices=["historical_2025", "forward_2026"],
        required=True,
        help="Scenario type"
    )
    parser.add_argument("--start", type=str, required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--bg-fips", type=str, default=None, help="Single block group FIPS")
    parser.add_argument("--output", type=str, default="need_scores.csv", help="Output CSV path")
    
    args = parser.parse_args()
    
    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)
    scenario = ScenarioType.HISTORICAL_2025 if args.scenario == "historical_2025" else ScenarioType.FORWARD_2026
    
    bg_list = [args.bg_fips] if args.bg_fips else None
    
    print(f"Running {scenario.value} simulation from {start_date} to {end_date}")
    
    try:
        results = compute_need_for_scenario(scenario, start_date, end_date, bg_list)
        results.to_csv(args.output, index=False)
        print(f"Results saved to {args.output}")
        print(f"Total rows: {len(results)}")
        print("\nSample output:")
        print(results.head())
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
