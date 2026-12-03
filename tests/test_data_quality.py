"""
Data Quality Validation Tests (validate_schema.py)
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 3 - Task A7)
"""

import sys
from pathlib import Path
import pytest
import pandas as pd

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.validate_schema import (
    validate_dataset,
    validate_business_rule,
    validate_required_columns,
    validate_no_nulls,
    validate_column_ranges,
    SchemaValidationError,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "sample_hour.csv"


@pytest.fixture
def sample_dataframe() -> pd.DataFrame:
    """Fixture returning a fresh copy of the valid sample dataset."""
    return pd.read_csv(FIXTURE_PATH)


# ==============================================================================
# 1. Valid Data Tests (Passing Cases)
# ==============================================================================

def test_validate_dataset_on_valid_fixture(sample_dataframe):
    """Verify that the valid sample dataset passes all validations."""
    is_valid = validate_dataset(sample_dataframe, strict=True)
    assert is_valid is True


def test_validate_business_rule_valid_data(sample_dataframe):
    """Verify that cnt == casual + registered holds for 100% of test rows."""
    ok, errors = validate_business_rule(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


def test_validate_required_columns_valid_data(sample_dataframe):
    """Verify that all 17 required columns are present."""
    ok, errors = validate_required_columns(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


def test_validate_no_nulls_valid_data(sample_dataframe):
    """Verify there are no null values in critical columns."""
    ok, errors = validate_no_nulls(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


# ==============================================================================
# 2. Robustness & Anomaly Detection Tests (Fail-Fast)
# ==============================================================================

def test_business_rule_violation_detected(sample_dataframe):
    """
    Business rule: cnt must equal casual + registered.
    Verify that tampering with cnt is immediately detected and raises an error.
    """
    corrupted_df = sample_dataframe.copy()
    # Inject a deliberate anomaly in the first row (incorrect cnt)
    corrupted_df.loc[0, "cnt"] = corrupted_df.loc[0, "casual"] + corrupted_df.loc[0, "registered"] + 999

    # Check unit function
    ok, errors = validate_business_rule(corrupted_df)
    assert ok is False
    assert len(errors) == 1
    assert "Business rule violated" in errors[0]

    # Check Fail-Fast in global validator
    with pytest.raises(SchemaValidationError) as exc_info:
        validate_dataset(corrupted_df, strict=True)
    assert "Business rule violated" in str(exc_info.value)


def test_missing_required_column_raises_error(sample_dataframe):
    """Verify that a missing required column is caught."""
    corrupted_df = sample_dataframe.drop(columns=["registered"])

    ok, errors = validate_required_columns(corrupted_df)
    assert ok is False
    assert "registered" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_critical_column_with_null_raises_error(sample_dataframe):
    """Verify that a null value in a critical key ('instant' or 'dteday') raises an error."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "instant"] = None

    ok, errors = validate_no_nulls(corrupted_df)
    assert ok is False
    assert "instant" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_hour_out_of_bounds_detected(sample_dataframe):
    """Verify that hour values must be between 0 and 23."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "hr"] = 25  # Invalid hour

    ok, errors = validate_column_ranges(corrupted_df)
    assert ok is False
    assert "hr" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_negative_rental_count_rejected(sample_dataframe):
    """Verify that negative rental counts are rejected."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "casual"] = -10

    ok, errors = validate_column_ranges(corrupted_df)
    assert ok is False
    assert "casual" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)
