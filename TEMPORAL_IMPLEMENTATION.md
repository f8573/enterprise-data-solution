# 2026+ Temporal Features Implementation

This document describes the implementation of temporal features for 2026+ forward-looking scenarios, treating LAUS (unemployment data) as non-blocking.

## Overview

The implementation addresses the temporal data gap between:
- **LAUS (unemployment)**: Available through 2025-11-30
- **GTFS (transit)**: Available from 2026-02-14 onwards
- **Weather**: Available from 2026-01-01 onwards

The solution allows 2026+ simulations to proceed using GTFS and weather data without requiring LAUS overlap.

## Key Components

### 1. Schema Changes (`schema.sql`)

Added `unemployment_rate_2025` column to `geo_counties`:

```sql
ALTER TABLE geo_counties
  ADD COLUMN unemployment_rate_2025 DECIMAL(5,2);
```

This static snapshot captures late 2025 unemployment rates for use as background context in 2026+ scenarios where time-varying LAUS data is not available.

### 2. Scenario Configuration (`scenario_config.py`)

Defines scenario dependency profiles:

```python
SCENARIO_DEPENDENCIES = {
    "historical_2025": {
        "required": ["Socioeconomic", "Facilities", "SyntheticAgents", "LAUS"],
        "optional": ["GTFS", "Weather", "Ridership"]
    },
    "forward_2026": {
        "required": ["Socioeconomic", "Facilities", "SyntheticAgents", "GTFS", "Weather"],
        "optional": ["LAUS", "Ridership"]
    }
}
```

Key differences:
- **Historical 2025**: LAUS is **required**, GTFS is optional
- **Forward 2026**: GTFS and Weather are **required**, LAUS is optional

#### Key Functions

- `validate_temporal_overlap()`: Main validation function that:
  - Reads coverage from `dataset_asof` table
  - Computes overlap only across **temporal** datasets (excludes structural datasets)
  - Returns effective window or raises `NoTemporalOverlapError`
  
- `classify_date_range()`: Automatically classifies a date range into scenario type
- `get_scenario_label()`: Returns human-readable labels for UI
- `get_data_availability_banner()`: Returns banner text explaining data limitations

#### Structural vs Temporal Datasets

Structural datasets (static background, don't constrain temporal window):
- `socioeconomic_data` - Block group poverty, vehicle access (2020-2025)
- `facilities` - Facility locations and capacities

Temporal datasets (must overlap with requested window):
- `GTFS` - Transit schedules (2026-02-14 to 2026-06-12)
- `weather_daily` - Weather observations (2026-01-01 to 2026-02-19+)
- `LAUS` - Monthly unemployment (2024-11-01 to 2025-11-30)

### 3. Simulation Models (`simulation_models.py`)

Provides scenario-aware need computation:

#### SimulationContext

```python
context = SimulationContext.for_forward_2026(engine, start_date, end_date)
# or
context = SimulationContext.for_historical_2025(engine, start_date, end_date)
```

Properties:
- `uses_time_varying_unemployment` - True for 2025 historical
- `uses_static_unemployment` - True for 2026+ forward

#### ZoneNeedCalculator

```python
calculator = ZoneNeedCalculator(context)
need = calculator.compute_zone_need("270530001001", sim_date=date(2026, 3, 15))
```

Need computation components:
1. **Base need score** - From `socioeconomic_data.need_score` (poverty, rent burden, no vehicle, food insecurity)
2. **Unemployment multiplier**:
   - 2025: Looks up LAUS for specific month
   - 2026+: Uses `geo_counties.unemployment_rate_2025`
3. **Transit factor** - Based on distance to nearest transit (can be enhanced with GTFS)
4. **Weather factor** - Placeholder for future weather integration

### 4. Data Loading Updates (`load_data.py`)

Added functions:

- `populate_static_unemployment_2025()` - Copies latest 2025 LAUS rates to `geo_counties.unemployment_rate_2025`
- `populate_missing_dataset_asof_defaults()` - Ensures all expected datasets have coverage entries
- `validate_dataset_coverage_overlap()` - Updated to use scenario profiles, allowing LAUS to be optional for 2026+

### 5. Unit Tests (`test_temporal_validator.py`)

30 test cases covering:
- Scenario dependency configuration
- Dataset name resolution
- Temporal overlap computation
- Validation for both scenario types
- Edge cases (single day overlap, empty coverage, etc.)

Run tests:
```bash
python test_temporal_validator.py
```

## Usage Examples

### Validate 2026+ Scenario

```python
from datetime import date
from scenario_config import validate_temporal_overlap, get_scenario_label

result = validate_temporal_overlap(
    "forward_2026",
    date(2026, 3, 1),
    date(2026, 3, 31)
)

print(f"Scenario: {get_scenario_label(result.scenario_type)}")
print(f"Effective window: {result.effective_start} to {result.effective_end}")

for info in result.info:
    print(f"Info: {info}")
```

### Run Simulation

```python
from datetime import date
from simulation_models import compute_need_for_scenario, ScenarioType

results = compute_need_for_scenario(
    ScenarioType.FORWARD_2026,
    date(2026, 3, 1),
    date(2026, 3, 31)
)

print(results.head())
```

### Classify User-Selected Date Range

```python
from scenario_config import classify_date_range, get_scenario_label, get_data_availability_banner

scenario_type = classify_date_range(date(2026, 3, 1), date(2026, 3, 31))
label = get_scenario_label(scenario_type)
banner = get_data_availability_banner(scenario_type)

print(f"Selected: {label}")
print(f"Banner: {banner}")
```

## UI/UX Integration

### Scenario Selection

When a user selects a date range:

1. Classify the range using `classify_date_range()`
2. Display the appropriate label from `get_scenario_label()`
3. Show the data availability banner from `get_data_availability_banner()`

### Example Banners

**Forward 2026:**
> "Unemployment and some economic indicators are only available through 2025. This simulation does not include time-varying unemployment; 2025 rates are used as a static background where relevant."

**Historical 2025:**
> "Transit schedules are not time-resolved for 2025; transit access is modeled from structural indicators (stop density, walkability) but not actual 2025 GTFS feeds."

### Chart Visibility

For 2026+ scenarios:
- **Hide** unemployment trend charts (time series unavailable)
- **Show** cross-sectional maps using `unemployment_rate_2025`
- **Show** GTFS-driven visuals (transit load by hour)
- **Show** weather impact charts

For 2025 scenarios:
- **Show** unemployment trends (monthly)
- **Hide** or gray-out GTFS time-series (structural transit only)

## Future Migration Path

When BLS publishes 2026 LAUS data:

1. Extend `dataset_asof` LAUS coverage_end into 2026
2. Add new rows to `laus_county` table
3. Optionally move LAUS from `optional` to `required` in `SCENARIO_DEPENDENCIES["forward_2026"]`
4. Update `ZoneNeedCalculator` to use time-varying LAUS for 2026+

This is a **config change + small model tweak**, not a redesign, because:
- Required vs optional is clearly separated
- Static vs time-varying unemployment is clearly distinguished
- The temporal validator handles overlap computation automatically

## Testing

All tests pass:

```
test_entirely_2025 ... ok
test_entirely_2026 ... ok
test_forward_2026_succeeds_without_laus ... ok
test_historical_2025_requires_laus ... ok
...
----------------------------------------------------------------------
Ran 30 tests in 0.194s
OK
```

## Files Modified/Created

| File | Description |
|------|-------------|
| `schema.sql` | Added `unemployment_rate_2025` column |
| `scenario_config.py` | New - Scenario dependencies and validation |
| `simulation_models.py` | New - Need computation with static unemployment |
| `load_data.py` | Added static unemployment population and updated validation |
| `test_temporal_validator.py` | New - Unit tests (30 tests) |
| `TEMPORAL_IMPLEMENTATION.md` | This documentation |
