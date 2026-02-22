"""
Scenario Configuration and Temporal Overlap Validator
=====================================================

This module provides scenario dependency profiles and temporal overlap validation
for 2025 historical vs 2026+ forward-looking scenarios.

Key Concepts:
- 2025 "historical" scenarios: Include time-varying LAUS (unemployment) data
- 2026+ "forward" scenarios: Use GTFS, weather, simulation outputs as fully temporal.
  LAUS is treated as optional; unemployment is either omitted or uses a static
  2025 background attribute (geo_counties.unemployment_rate_2025).

Usage:
    from scenario_config import validate_temporal_overlap, SCENARIO_DEPENDENCIES
    
    # For 2026+ scenario
    start, end = validate_temporal_overlap("forward_2026", date(2026, 3, 1), date(2026, 3, 31))
    
    # For 2025 historical scenario  
    start, end = validate_temporal_overlap("historical_2025", date(2025, 6, 1), date(2025, 6, 30))
"""

from datetime import date
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
import os


# =============================================================================
# Scenario Dependency Profiles
# =============================================================================

SCENARIO_DEPENDENCIES: Dict[str, Dict[str, List[str]]] = {
    "historical_2025": {
        "required": ["Socioeconomic", "Facilities", "SyntheticAgents", "LAUS"],
        "optional": ["GTFS", "Weather", "Ridership"],
        "description": "2025 historical analysis with time-varying unemployment data",
        "max_date": date(2025, 12, 31),
    },
    "forward_2026": {
        "required": ["Socioeconomic", "Facilities", "SyntheticAgents", "GTFS", "Weather"],
        "optional": ["LAUS", "Ridership"],
        "description": "2026+ forward-looking simulation with transit and weather; unemployment is static/omitted",
        "min_date": date(2026, 1, 1),
    },
}

# Dataset name mapping (internal names -> dataset_asof.dataset_name)
# These are the expected entries in the dataset_asof table.
# If a dataset is not expected to have a coverage entry, map to empty list.
DATASET_NAME_MAPPING: Dict[str, List[str]] = {
    "Socioeconomic": ["socioeconomic_data"],
    "Facilities": ["facilities"],
    "SyntheticAgents": [],  # Generated data - no coverage entry required
    "LAUS": ["LAUS"],
    "GTFS": ["GTFS"],
    "Weather": ["weather_daily"],
    "Ridership": ["transit_ridership"],
}

# Datasets that provide structural/static background data and should not
# constrain the temporal overlap calculation. These are assumed to be
# valid for all time periods of interest.
STRUCTURAL_DATASETS: List[str] = [
    "socioeconomic_data",  # Block group attributes (poverty, vehicle access)
    "facilities",          # Facility locations and capacities
]


# =============================================================================
# Exceptions
# =============================================================================

class NoTemporalOverlapError(Exception):
    """Raised when required datasets have no overlapping temporal coverage."""
    pass


class ScenarioConfigError(Exception):
    """Raised when scenario configuration is invalid."""
    pass


class DatasetCoverageError(Exception):
    """Raised when required dataset coverage metadata is missing."""
    pass


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class DatasetCoverage:
    """Represents temporal coverage for a single dataset."""
    dataset_name: str
    coverage_start: date
    coverage_end: date
    as_of_date: Optional[date] = None
    source_version: Optional[str] = None
    
    @property
    def is_valid(self) -> bool:
        """Check if coverage window is valid (start <= end)."""
        return self.coverage_start <= self.coverage_end


@dataclass
class ValidationResult:
    """Result of temporal overlap validation."""
    scenario_type: str
    requested_start: date
    requested_end: date
    effective_start: date
    effective_end: date
    required_datasets: List[str]
    optional_datasets: List[str]
    coverage_details: Dict[str, DatasetCoverage]
    warnings: List[str]
    info: List[str]


# =============================================================================
# Coverage Retrieval
# =============================================================================

def get_coverage_from_db(
    dataset_names: List[str],
    db_url: Optional[str] = None
) -> Dict[str, DatasetCoverage]:
    """
    Retrieve coverage windows from database dataset_asof table.
    
    Args:
        dataset_names: List of dataset names to retrieve
        db_url: Database connection URL (optional, defaults to env var)
        
    Returns:
        Dict mapping dataset_name -> DatasetCoverage
        
    Raises:
        DatasetCoverageError: If required dataset coverage not found in DB
    """
    import pandas as pd
    from sqlalchemy import create_engine, text
    
    if db_url is None:
        db_url = os.environ.get(
            "DATABASE_URL",
            "postgresql://postgres:password@localhost:5432/foodaccess"
        )
    
    engine = create_engine(db_url)
    
    # Query dataset_asof table
    with engine.connect() as conn:
        result = conn.execute(text(
            """
            SELECT dataset_name, coverage_start, coverage_end, 
                   as_of_date, source_version
            FROM dataset_asof
            WHERE dataset_name = ANY(:names)
            """
        ), {"names": dataset_names})
        
        rows = result.fetchall()
    
    coverage = {}
    for row in rows:
        coverage[row[0]] = DatasetCoverage(
            dataset_name=row[0],
            coverage_start=row[1] if isinstance(row[1], date) else date.fromisoformat(str(row[1])),
            coverage_end=row[2] if isinstance(row[2], date) else date.fromisoformat(str(row[2])),
            as_of_date=row[3],
            source_version=row[4]
        )
    
    return coverage


def get_coverage_from_csv(
    dataset_names: List[str],
    csv_path: Optional[str] = None
) -> Dict[str, DatasetCoverage]:
    """
    Retrieve coverage windows from CSV file (fallback for offline/testing).
    
    Args:
        dataset_names: List of dataset names to retrieve
        csv_path: Path to dataset_asof.csv (optional)
        
    Returns:
        Dict mapping dataset_name -> DatasetCoverage
    """
    import pandas as pd
    
    if csv_path is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        csv_path = os.path.join(base_dir, "output", "dataset_asof.csv")
    
    if not os.path.exists(csv_path):
        raise DatasetCoverageError(f"Coverage CSV not found: {csv_path}")
    
    df = pd.read_csv(csv_path)
    
    coverage = {}
    for _, row in df.iterrows():
        name = str(row.get("dataset_name", ""))
        if name in dataset_names:
            coverage[name] = DatasetCoverage(
                dataset_name=name,
                coverage_start=pd.to_datetime(row["coverage_start"]).date(),
                coverage_end=pd.to_datetime(row["coverage_end"]).date(),
                as_of_date=pd.to_datetime(row.get("as_of_date")).date() if pd.notna(row.get("as_of_date")) else None,
                source_version=str(row.get("source_version", "")) if pd.notna(row.get("source_version")) else None
            )
    
    return coverage


def get_coverage(
    dataset_names: List[str],
    use_db: bool = True,
    db_url: Optional[str] = None,
    csv_path: Optional[str] = None
) -> Dict[str, DatasetCoverage]:
    """
    Retrieve coverage windows for specified datasets.
    
    Tries database first, falls back to CSV if use_db=False or DB unavailable.
    
    Args:
        dataset_names: List of dataset names to retrieve
        use_db: Whether to try database first
        db_url: Database connection URL (optional)
        csv_path: Path to coverage CSV (optional)
        
    Returns:
        Dict mapping dataset_name -> DatasetCoverage
    """
    if use_db:
        try:
            return get_coverage_from_db(dataset_names, db_url)
        except Exception:
            pass  # Fall back to CSV
    
    return get_coverage_from_csv(dataset_names, csv_path)


# =============================================================================
# Overlap Computation
# =============================================================================

def compute_overlap(
    coverage_dict: Dict[str, DatasetCoverage]
) -> Optional[Tuple[date, date]]:
    """
    Compute the intersection of all coverage windows.
    
    Args:
        coverage_dict: Dict mapping dataset_name -> DatasetCoverage
        
    Returns:
        Tuple of (overlap_start, overlap_end) or None if no overlap
    """
    if not coverage_dict:
        return None
    
    coverages = list(coverage_dict.values())
    
    # Find latest start and earliest end
    start = max(c.coverage_start for c in coverages)
    end = min(c.coverage_end for c in coverages)
    
    if start > end:
        return None
    
    return (start, end)


def resolve_dataset_names(dependency_names: List[str]) -> List[str]:
    """
    Resolve high-level dependency names to actual dataset names.
    
    Args:
        dependency_names: List of dependency names from SCENARIO_DEPENDENCIES
        
    Returns:
        List of actual dataset_asof.dataset_name values
    """
    resolved = []
    for dep in dependency_names:
        if dep in DATASET_NAME_MAPPING:
            resolved.extend(DATASET_NAME_MAPPING[dep])
        else:
            resolved.append(dep)  # Assume it's already a dataset name
    return resolved


# =============================================================================
# Main Validation Function
# =============================================================================

def validate_temporal_overlap(
    scenario_type: str,
    requested_start: date,
    requested_end: date,
    use_db: bool = True,
    db_url: Optional[str] = None,
    csv_path: Optional[str] = None
) -> ValidationResult:
    """
    Validate temporal overlap for a scenario with requested date range.
    
    This is the main entry point for temporal validation. It:
    1. Looks up the scenario's required vs optional datasets
    2. Retrieves coverage metadata for required datasets only
    3. Computes the overlap window across required datasets
    4. Intersects with the requested date range
    5. Returns the effective window or raises NoTemporalOverlapError
    
    Args:
        scenario_type: Scenario type key (e.g., "forward_2026", "historical_2025")
        requested_start: Requested simulation/analysis start date
        requested_end: Requested simulation/analysis end date
        use_db: Whether to try database first for coverage metadata
        db_url: Database connection URL (optional)
        csv_path: Path to coverage CSV (optional)
        
    Returns:
        ValidationResult with effective dates and metadata
        
    Raises:
        ScenarioConfigError: If scenario_type is not recognized
        NoTemporalOverlapError: If required datasets have no overlap or requested
                               window is outside supported range
        DatasetCoverageError: If required dataset coverage metadata is missing
        
    Example:
        >>> result = validate_temporal_overlap("forward_2026", date(2026, 3, 1), date(2026, 3, 31))
        >>> print(f"Effective window: {result.effective_start} to {result.effective_end}")
        
        >>> # This would raise NoTemporalOverlapError because LAUS is required for 2025:
        >>> result = validate_temporal_overlap("historical_2025", date(2026, 3, 1), date(2026, 3, 31))
        Traceback (most recent call last):
            ...
        NoTemporalOverlapError: Requested window lies outside LAUS coverage
    """
    # Validate scenario type
    if scenario_type not in SCENARIO_DEPENDENCIES:
        raise ScenarioConfigError(
            f"Unknown scenario type: {scenario_type}. "
            f"Valid types: {list(SCENARIO_DEPENDENCIES.keys())}"
        )
    
    config = SCENARIO_DEPENDENCIES[scenario_type]
    required_deps = config["required"]
    optional_deps = config.get("optional", [])
    
    # Resolve dependency names to actual dataset names
    # Filter out empty mappings (datasets that don't need coverage entries)
    required_datasets = [d for d in resolve_dataset_names(required_deps) if d]
    optional_datasets = [d for d in resolve_dataset_names(optional_deps) if d]
    
    # Retrieve coverage for required datasets
    coverage = get_coverage(required_datasets, use_db=use_db, db_url=db_url, csv_path=csv_path)
    
    # Check for missing required coverage
    missing = [d for d in required_datasets if d not in coverage]
    if missing:
        raise DatasetCoverageError(
            f"Missing coverage metadata for required datasets: {missing}. "
            f"Ensure dataset_asof is populated."
        )
    
    # Separate temporal datasets from structural/static datasets
    # Structural datasets provide background context and should not constrain
    # the temporal overlap calculation
    temporal_datasets = {k: v for k, v in coverage.items() if k not in STRUCTURAL_DATASETS}
    structural_datasets = {k: v for k, v in coverage.items() if k in STRUCTURAL_DATASETS}
    
    # Compute overlap across temporal datasets only
    # (structural datasets don't constrain the temporal window)
    overlap = compute_overlap(temporal_datasets)
    if overlap is None:
        # Build detailed error message
        details = "\n".join(
            f"  {name}: {c.coverage_start} to {c.coverage_end}"
            for name, c in temporal_datasets.items()
        )
        raise NoTemporalOverlapError(
            f"Required temporal datasets for '{scenario_type}' have no overlap.\n"
            f"Coverage windows:\n{details}"
        )
    
    eff_start, eff_end = overlap
    
    # Intersect with requested window
    final_start = max(eff_start, requested_start)
    final_end = min(eff_end, requested_end)
    
    if final_start > final_end:
        raise NoTemporalOverlapError(
            f"Requested window ({requested_start} to {requested_end}) lies outside "
            f"supported overlap window ({eff_start} to {eff_end}) for '{scenario_type}'."
        )
    
    # Build result with warnings/info
    warnings = []
    info = []
    
    # Check scenario date constraints
    if "max_date" in config and final_end > config["max_date"]:
        warnings.append(
            f"Requested end date ({final_end}) exceeds recommended maximum "
            f"({config['max_date']}) for {scenario_type}. Results may be unreliable."
        )
    
    if "min_date" in config and final_start < config["min_date"]:
        warnings.append(
            f"Requested start date ({final_start}) is before recommended minimum "
            f"({config['min_date']}) for {scenario_type}. Results may be unreliable."
        )
    
    # Check optional dataset availability
    optional_coverage = get_coverage(optional_datasets, use_db=use_db, db_url=db_url, csv_path=csv_path)
    unavailable_optional = [d for d in optional_datasets if d not in optional_coverage]
    if unavailable_optional:
        info.append(
            f"Optional datasets not available (will be skipped): {unavailable_optional}"
        )
    
    # For 2026+ scenarios, note that LAUS is not being used as time series
    if scenario_type == "forward_2026":
        info.append(
            "LAUS (unemployment) is treated as optional for 2026+ scenarios. "
            "Time-varying unemployment will not be included; use static "
            "unemployment_rate_2025 from geo_counties if background economic "
            "context is needed."
        )
    
    return ValidationResult(
        scenario_type=scenario_type,
        requested_start=requested_start,
        requested_end=requested_end,
        effective_start=final_start,
        effective_end=final_end,
        required_datasets=required_datasets,
        optional_datasets=optional_datasets,
        coverage_details={**temporal_datasets, **structural_datasets},
        warnings=warnings,
        info=info
    )


def get_scenario_info(scenario_type: str) -> Dict[str, Any]:
    """
    Get information about a scenario type.
    
    Args:
        scenario_type: Scenario type key
        
    Returns:
        Dict with scenario configuration details
    """
    if scenario_type not in SCENARIO_DEPENDENCIES:
        raise ScenarioConfigError(f"Unknown scenario type: {scenario_type}")
    
    config = SCENARIO_DEPENDENCIES[scenario_type].copy()
    config["resolved_required"] = resolve_dataset_names(config["required"])
    config["resolved_optional"] = resolve_dataset_names(config.get("optional", []))
    return config


def list_scenarios() -> List[str]:
    """List all available scenario types."""
    return list(SCENARIO_DEPENDENCIES.keys())


# =============================================================================
# Convenience Functions for UI/Frontend
# =============================================================================

def classify_date_range(start_date: date, end_date: date) -> str:
    """
    Classify a date range into a recommended scenario type.
    
    Args:
        start_date: Range start date
        end_date: Range end date
        
    Returns:
        Recommended scenario type key
    """
    # If entirely within 2025 and before LAUS end
    if end_date <= date(2025, 12, 31):
        return "historical_2025"
    
    # If entirely within 2026+
    if start_date >= date(2026, 1, 1):
        return "forward_2026"
    
    # Spanning both - recommend based on which has more days
    days_2025 = (min(end_date, date(2025, 12, 31)) - start_date).days + 1
    days_2026 = (end_date - max(start_date, date(2026, 1, 1))).days + 1
    
    if days_2025 >= days_2026:
        return "historical_2025"
    return "forward_2026"


def get_scenario_label(scenario_type: str) -> str:
    """
    Get a human-readable label for a scenario type.
    
    Args:
        scenario_type: Scenario type key
        
    Returns:
        Human-readable label string
    """
    labels = {
        "historical_2025": "Historical (2025, includes unemployment)",
        "forward_2026": "Forward-looking (2026+, includes transit & weather; unemployment static/omitted)",
    }
    return labels.get(scenario_type, scenario_type)


def get_data_availability_banner(scenario_type: str) -> str:
    """
    Get a data availability banner message for a scenario type.
    
    Args:
        scenario_type: Scenario type key
        
    Returns:
        Banner message explaining data availability
    """
    banners = {
        "forward_2026": (
            "Unemployment and some economic indicators are only available through 2025. "
            "This simulation does not include time-varying unemployment; 2025 rates are "
            "used as a static background where relevant (see geo_counties.unemployment_rate_2025)."
        ),
        "historical_2025": (
            "Transit schedules are not time-resolved for 2025; transit access is modeled "
            "from structural indicators (stop density, walkability) but not actual 2025 GTFS feeds."
        ),
    }
    return banners.get(scenario_type, "")


# =============================================================================
# Command-line interface
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Temporal overlap validator")
    parser.add_argument("--scenario", choices=list_scenarios(), required=True,
                        help="Scenario type")
    parser.add_argument("--start", type=str, required=True,
                        help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, required=True,
                        help="End date (YYYY-MM-DD)")
    parser.add_argument("--csv", type=str, default=None,
                        help="Path to dataset_asof.csv")
    parser.add_argument("--use-db", action="store_true",
                        help="Use database for coverage lookup")
    
    args = parser.parse_args()
    
    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)
    
    try:
        result = validate_temporal_overlap(
            args.scenario, start_date, end_date,
            use_db=args.use_db, csv_path=args.csv
        )
        
        print(f"Scenario: {result.scenario_type}")
        print(f"Label: {get_scenario_label(result.scenario_type)}")
        print(f"Requested: {result.requested_start} to {result.requested_end}")
        print(f"Effective: {result.effective_start} to {result.effective_end}")
        print(f"Required datasets: {result.required_datasets}")
        print(f"Optional datasets: {result.optional_datasets}")
        
        if result.info:
            print("\nInfo:")
            for msg in result.info:
                print(f"  - {msg}")
        
        if result.warnings:
            print("\nWarnings:")
            for msg in result.warnings:
                print(f"  - {msg}")
        
        print(f"\n{get_data_availability_banner(result.scenario_type)}")
        
    except NoTemporalOverlapError as e:
        print(f"ERROR: {e}")
        exit(1)
    except Exception as e:
        print(f"ERROR: {e}")
        exit(1)
