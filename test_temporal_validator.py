"""
Unit Tests for Temporal Validator and Scenario Configuration
=============================================================

Tests for:
- Scenario dependency configuration
- Temporal overlap validation
- 2026+ forward scenarios (LAUS non-blocking)
- 2025 historical scenarios (LAUS required)

Run with: python test_temporal_validator.py
"""

import unittest
from datetime import date
from unittest.mock import patch, MagicMock
import tempfile
import os
import pandas as pd

from scenario_config import (
    SCENARIO_DEPENDENCIES,
    validate_temporal_overlap,
    compute_overlap,
    resolve_dataset_names,
    classify_date_range,
    get_scenario_label,
    get_data_availability_banner,
    NoTemporalOverlapError,
    ScenarioConfigError,
    DatasetCoverageError,
    DatasetCoverage,
    ValidationResult,
)


class TestScenarioDependencies(unittest.TestCase):
    """Test scenario dependency configuration."""
    
    def test_historical_2025_has_laus_required(self):
        """LAUS should be in required datasets for historical_2025."""
        config = SCENARIO_DEPENDENCIES["historical_2025"]
        self.assertIn("LAUS", config["required"])
        self.assertIn("Socioeconomic", config["required"])
        self.assertIn("Facilities", config["required"])
        
    def test_forward_2026_has_laus_optional(self):
        """LAUS should be in optional datasets for forward_2026, not required."""
        config = SCENARIO_DEPENDENCIES["forward_2026"]
        self.assertIn("LAUS", config["optional"])
        self.assertNotIn("LAUS", config["required"])
        
    def test_forward_2026_has_gtfs_weather_required(self):
        """GTFS and Weather should be required for forward_2026."""
        config = SCENARIO_DEPENDENCIES["forward_2026"]
        self.assertIn("GTFS", config["required"])
        self.assertIn("Weather", config["required"])
        
    def test_historical_2025_has_gtfs_optional(self):
        """GTFS should be optional for historical_2025."""
        config = SCENARIO_DEPENDENCIES["historical_2025"]
        self.assertIn("GTFS", config["optional"])
        self.assertNotIn("GTFS", config["required"])


class TestResolveDatasetNames(unittest.TestCase):
    """Test resolution of dependency names to dataset names."""
    
    def test_resolve_laus(self):
        """LAUS should resolve to ['LAUS']."""
        result = resolve_dataset_names(["LAUS"])
        self.assertEqual(result, ["LAUS"])
        
    def test_resolve_socioeconomic(self):
        """Socioeconomic should resolve to ['socioeconomic_data']."""
        result = resolve_dataset_names(["Socioeconomic"])
        self.assertEqual(result, ["socioeconomic_data"])
        
    def test_resolve_multiple(self):
        """Multiple dependencies should resolve correctly."""
        result = resolve_dataset_names(["LAUS", "GTFS", "Weather"])
        self.assertEqual(result, ["LAUS", "GTFS", "weather_daily"])


class TestComputeOverlap(unittest.TestCase):
    """Test overlap computation."""
    
    def test_overlapping_windows(self):
        """Overlapping windows should return intersection."""
        coverage = {
            "A": DatasetCoverage("A", date(2026, 1, 1), date(2026, 6, 30)),
            "B": DatasetCoverage("B", date(2026, 3, 1), date(2026, 12, 31)),
        }
        result = compute_overlap(coverage)
        self.assertEqual(result, (date(2026, 3, 1), date(2026, 6, 30)))
        
    def test_non_overlapping_windows(self):
        """Non-overlapping windows should return None."""
        coverage = {
            "A": DatasetCoverage("A", date(2024, 1, 1), date(2024, 12, 31)),
            "B": DatasetCoverage("B", date(2026, 1, 1), date(2026, 12, 31)),
        }
        result = compute_overlap(coverage)
        self.assertIsNone(result)
        
    def test_exact_match(self):
        """Identical windows should return that window."""
        coverage = {
            "A": DatasetCoverage("A", date(2026, 2, 14), date(2026, 6, 12)),
            "B": DatasetCoverage("B", date(2026, 2, 14), date(2026, 6, 12)),
        }
        result = compute_overlap(coverage)
        self.assertEqual(result, (date(2026, 2, 14), date(2026, 6, 12)))
        
    def test_single_dataset(self):
        """Single dataset should return its window."""
        coverage = {
            "A": DatasetCoverage("A", date(2026, 1, 1), date(2026, 12, 31)),
        }
        result = compute_overlap(coverage)
        self.assertEqual(result, (date(2026, 1, 1), date(2026, 12, 31)))


class TestValidateTemporalOverlap(unittest.TestCase):
    """Test temporal overlap validation with mocked coverage data."""
    
    def setUp(self):
        """Set up test fixtures."""
        # Create a temporary CSV with test coverage data
        self.temp_dir = tempfile.mkdtemp()
        self.csv_path = os.path.join(self.temp_dir, "test_dataset_asof.csv")
        
        # Test data simulating:
        # - GTFS: 2026-02-14 to 2026-06-12
        # - Weather: 1877-08-05 to 2026-02-19 (but we'll use a realistic subset)
        # - LAUS: 2024-11-01 to 2025-11-30
        # - Socioeconomic: 2020-01-01 to 2025-12-31
        # Test data simulates realistic coverage windows:
        # - GTFS: 2026-02-14 to 2026-06-12 (transit feed window)
        # - Weather: 2026-01-01 to 2026-06-30 (extended to cover GTFS window)
        # - LAUS: 2024-11-01 to 2025-11-30 (BLS data through late 2025)
        # - Socioeconomic/Facilities: structural data (static background)
        test_data = {
            "dataset_name": ["GTFS", "weather_daily", "LAUS", "socioeconomic_data", "facilities", "synthetic_agents"],
            "coverage_start": ["2026-02-14", "2026-01-01", "2024-11-01", "2020-01-01", "2024-01-01", "2024-01-01"],
            "coverage_end": ["2026-06-12", "2026-06-30", "2025-11-30", "2025-12-31", "2025-12-31", "2025-12-31"],
            "as_of_date": ["2026-02-21"] * 6,
            "source_version": ["v1"] * 6,
        }
        pd.DataFrame(test_data).to_csv(self.csv_path, index=False)
        
    def tearDown(self):
        """Clean up test fixtures."""
        import shutil
        shutil.rmtree(self.temp_dir)
        
    def test_forward_2026_succeeds_without_laus(self):
        """
        2026+ forward scenario should succeed even without LAUS overlap.
        
        This is the key test for the implementation plan - LAUS should NOT block
        2026+ scenarios because it's marked as optional.
        """
        # Request 2026-03-01 to 2026-03-31 (within GTFS and weather overlap)
        result = validate_temporal_overlap(
            "forward_2026",
            date(2026, 3, 1),
            date(2026, 3, 31),
            use_db=False,
            csv_path=self.csv_path
        )
        
        self.assertEqual(result.scenario_type, "forward_2026")
        self.assertEqual(result.effective_start, date(2026, 3, 1))
        self.assertEqual(result.effective_end, date(2026, 3, 31))
        self.assertNotIn("LAUS", result.required_datasets)
        
    def test_forward_2026_fails_without_gtfs(self):
        """2026+ forward scenario should fail without GTFS (it's required)."""
        # Create CSV without GTFS (for testing that forward_2026 requires GTFS)
        bad_data = {
            "dataset_name": ["weather_daily", "LAUS", "socioeconomic_data", "facilities", "synthetic_agents"],
            "coverage_start": ["2026-01-01", "2024-11-01", "2020-01-01", "2024-01-01", "2024-01-01"],
            "coverage_end": ["2026-06-30", "2025-11-30", "2025-12-31", "2025-12-31", "2025-12-31"],
            "as_of_date": ["2026-02-21"] * 5,
            "source_version": ["v1"] * 5,
        }
        bad_csv = os.path.join(self.temp_dir, "bad_dataset_asof.csv")
        pd.DataFrame(bad_data).to_csv(bad_csv, index=False)
        
        with self.assertRaises(DatasetCoverageError) as context:
            validate_temporal_overlap(
                "forward_2026",
                date(2026, 3, 1),
                date(2026, 3, 31),
                use_db=False,
                csv_path=bad_csv
            )
        
        self.assertIn("GTFS", str(context.exception))
        
    def test_historical_2025_requires_laus(self):
        """2025 historical scenario should require LAUS."""
        # Create CSV without LAUS (for testing that historical_2025 requires LAUS)
        bad_data = {
            "dataset_name": ["GTFS", "weather_daily", "socioeconomic_data", "facilities", "synthetic_agents"],
            "coverage_start": ["2026-02-14", "2026-01-01", "2020-01-01", "2024-01-01", "2024-01-01"],
            "coverage_end": ["2026-06-12", "2026-06-30", "2025-12-31", "2025-12-31", "2025-12-31"],
            "as_of_date": ["2026-02-21"] * 5,
            "source_version": ["v1"] * 5,
        }
        bad_csv = os.path.join(self.temp_dir, "bad_dataset_asof.csv")
        pd.DataFrame(bad_data).to_csv(bad_csv, index=False)
        
        with self.assertRaises(DatasetCoverageError) as context:
            validate_temporal_overlap(
                "historical_2025",
                date(2025, 6, 1),
                date(2025, 6, 30),
                use_db=False,
                csv_path=bad_csv
            )
        
        self.assertIn("LAUS", str(context.exception))
        
    def test_historical_2025_succeeds_with_laus(self):
        """2025 historical scenario should succeed with LAUS coverage."""
        result = validate_temporal_overlap(
            "historical_2025",
            date(2025, 6, 1),
            date(2025, 6, 30),
            use_db=False,
            csv_path=self.csv_path
        )
        
        self.assertEqual(result.scenario_type, "historical_2025")
        self.assertIn("LAUS", result.required_datasets)
        self.assertEqual(result.effective_start, date(2025, 6, 1))
        self.assertEqual(result.effective_end, date(2025, 6, 30))
        
    def test_requested_window_outside_overlap_fails(self):
        """Requested window outside overlap should raise NoTemporalOverlapError."""
        # Request 2027 dates (outside all coverage)
        with self.assertRaises(NoTemporalOverlapError) as context:
            validate_temporal_overlap(
                "forward_2026",
                date(2027, 1, 1),
                date(2027, 1, 31),
                use_db=False,
                csv_path=self.csv_path
            )
        
        self.assertIn("outside", str(context.exception).lower())
        
    def test_unknown_scenario_raises_error(self):
        """Unknown scenario type should raise ScenarioConfigError."""
        with self.assertRaises(ScenarioConfigError):
            validate_temporal_overlap(
                "unknown_scenario",
                date(2026, 3, 1),
                date(2026, 3, 31),
                use_db=False,
                csv_path=self.csv_path
            )
            
    def test_info_message_for_forward_2026(self):
        """2026+ scenario should include info about LAUS being optional."""
        result = validate_temporal_overlap(
            "forward_2026",
            date(2026, 3, 1),
            date(2026, 3, 7),
            use_db=False,
            csv_path=self.csv_path
        )
        
        # Should have info about LAUS being optional
        laus_info = [msg for msg in result.info if "LAUS" in msg or "unemployment" in msg.lower()]
        self.assertTrue(len(laus_info) > 0, "Should include info about LAUS being optional")


class TestClassifyDateRange(unittest.TestCase):
    """Test date range classification."""
    
    def test_entirely_2025(self):
        """Date range entirely in 2025 should classify as historical_2025."""
        result = classify_date_range(date(2025, 6, 1), date(2025, 6, 30))
        self.assertEqual(result, "historical_2025")
        
    def test_entirely_2026(self):
        """Date range entirely in 2026+ should classify as forward_2026."""
        result = classify_date_range(date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual(result, "forward_2026")
        
    def test_spanning_both_years(self):
        """Date range spanning years should classify based on majority."""
        # More days in 2025
        result = classify_date_range(date(2025, 11, 1), date(2026, 1, 15))
        self.assertEqual(result, "historical_2025")
        
        # More days in 2026
        result = classify_date_range(date(2025, 12, 15), date(2026, 3, 31))
        self.assertEqual(result, "forward_2026")
        
    def test_exact_boundary(self):
        """Date range ending on 2025-12-31 should be historical."""
        result = classify_date_range(date(2025, 12, 1), date(2025, 12, 31))
        self.assertEqual(result, "historical_2025")
        
    def test_exact_start_2026(self):
        """Date range starting on 2026-01-01 should be forward."""
        result = classify_date_range(date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(result, "forward_2026")


class TestScenarioLabels(unittest.TestCase):
    """Test scenario label and banner functions."""
    
    def test_historical_2025_label(self):
        """Historical 2025 should have appropriate label."""
        label = get_scenario_label("historical_2025")
        self.assertIn("2025", label)
        self.assertIn("unemployment", label.lower())
        
    def test_forward_2026_label(self):
        """Forward 2026 should have appropriate label."""
        label = get_scenario_label("forward_2026")
        self.assertIn("2026", label)
        self.assertIn("transit", label.lower())
        self.assertIn("weather", label.lower())
        
    def test_forward_2026_banner(self):
        """Forward 2026 should have appropriate banner."""
        banner = get_data_availability_banner("forward_2026")
        self.assertIn("2025", banner)
        self.assertIn("static", banner.lower())
        self.assertIn("unemployment", banner.lower())
        
    def test_historical_2025_banner(self):
        """Historical 2025 should have appropriate banner."""
        banner = get_data_availability_banner("historical_2025")
        self.assertIn("2025", banner)
        self.assertIn("transit", banner.lower())


class TestValidationResult(unittest.TestCase):
    """Test ValidationResult dataclass."""
    
    def test_result_structure(self):
        """ValidationResult should have expected structure."""
        coverage = {
            "GTFS": DatasetCoverage("GTFS", date(2026, 2, 14), date(2026, 6, 12)),
        }
        
        result = ValidationResult(
            scenario_type="forward_2026",
            requested_start=date(2026, 3, 1),
            requested_end=date(2026, 3, 31),
            effective_start=date(2026, 3, 1),
            effective_end=date(2026, 3, 31),
            required_datasets=["GTFS", "weather_daily"],
            optional_datasets=["LAUS"],
            coverage_details=coverage,
            warnings=[],
            info=["Test info"]
        )
        
        self.assertEqual(result.scenario_type, "forward_2026")
        self.assertEqual(result.effective_start, date(2026, 3, 1))
        self.assertEqual(result.effective_end, date(2026, 3, 31))
        self.assertEqual(len(result.info), 1)


class TestEdgeCases(unittest.TestCase):
    """Test edge cases and boundary conditions."""
    
    def test_single_day_overlap(self):
        """Single day overlap should still work."""
        temp_dir = tempfile.mkdtemp()
        csv_path = os.path.join(temp_dir, "test.csv")
        
        data = {
            "dataset_name": ["GTFS", "weather_daily", "socioeconomic_data", "facilities", "synthetic_agents"],
            "coverage_start": ["2026-02-14"] * 5,
            "coverage_end": ["2026-02-14"] * 5,
            "as_of_date": ["2026-02-21"] * 5,
            "source_version": ["v1"] * 5,
        }
        pd.DataFrame(data).to_csv(csv_path, index=False)
        
        result = validate_temporal_overlap(
            "forward_2026",
            date(2026, 2, 14),
            date(2026, 2, 14),
            use_db=False,
            csv_path=csv_path
        )
        
        self.assertEqual(result.effective_start, date(2026, 2, 14))
        self.assertEqual(result.effective_end, date(2026, 2, 14))
        
        import shutil
        shutil.rmtree(temp_dir)
        
    def test_empty_coverage_fails_gracefully(self):
        """Empty coverage should raise appropriate error."""
        temp_dir = tempfile.mkdtemp()
        csv_path = os.path.join(temp_dir, "test.csv")
        
        # Empty CSV (just headers)
        data = {
            "dataset_name": [],
            "coverage_start": [],
            "coverage_end": [],
            "as_of_date": [],
            "source_version": [],
        }
        pd.DataFrame(data).to_csv(csv_path, index=False)
        
        with self.assertRaises(DatasetCoverageError):
            validate_temporal_overlap(
                "forward_2026",
                date(2026, 3, 1),
                date(2026, 3, 31),
                use_db=False,
                csv_path=csv_path
            )
        
        import shutil
        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    # Run with verbose output
    unittest.main(verbosity=2)
