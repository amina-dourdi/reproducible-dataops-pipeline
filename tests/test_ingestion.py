"""
Unit Tests for the Ingestion Module (load_data.py)
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 3 - Task A6)
"""

import sys
from pathlib import Path
import pytest
import pandas as pd
import duckdb

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.load_data import load_raw_data
from ingestion.validate_schema import SchemaValidationError

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "sample_hour.csv"


def test_fixture_file_exists():
    """Verify that the sample fixture dataset exists and is non-empty."""
    assert FIXTURE_PATH.exists(), f"Fixture '{FIXTURE_PATH}' not found."
    df = pd.read_csv(FIXTURE_PATH)
    assert len(df) > 0, "Fixture must not be empty."
    assert len(df.columns) == 17, "Fixture must contain all 17 expected columns."


def test_load_raw_data_success(tmp_path):
    """
    Verify end-to-end loading of a valid CSV file into a temporary DuckDB database.
    Check that the returned row count and database row count match the fixture.
    """
    test_db = tmp_path / "test_bike_sharing.duckdb"
    table_name = "test_raw_bike_hour"

    # Run ingestion
    total_loaded = load_raw_data(
        csv_path=str(FIXTURE_PATH),
        db_path=str(test_db),
        table_name=table_name,
        validate=True,
    )

    # Check function return value and database creation
    assert total_loaded == 25, f"Expected 25 rows, got {total_loaded}."
    assert test_db.exists(), "Temporary DuckDB file should have been created."

    # Verify directly in DuckDB
    con = duckdb.connect(str(test_db))
    try:
        count_in_db = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        assert count_in_db == 25, f"Row count in DuckDB ({count_in_db}) != 25."

        # Verify created columns (c[1] is the column name in PRAGMA table_info)
        cols = [c[1] for c in con.execute(f"PRAGMA table_info('{table_name}')").fetchall()]
        assert "instant" in cols
        assert "casual" in cols
        assert "registered" in cols
        assert "cnt" in cols
    finally:
        con.close()


def test_load_raw_data_file_not_found(tmp_path):
    """Verify that FileNotFoundError is raised when the source file does not exist."""
    test_db = tmp_path / "test.duckdb"
    fake_csv = tmp_path / "non_existent_dataset.csv"

    with pytest.raises(FileNotFoundError) as exc_info:
        load_raw_data(csv_path=str(fake_csv), db_path=str(test_db))

    assert "Data file not found" in str(exc_info.value)


def test_load_raw_data_schema_failure_aborts_insertion(tmp_path):
    """
    Verify the DataOps Fail-Fast principle:
    If the data violates the schema, ingestion fails and no data is inserted.
    """
    test_db = tmp_path / "fail_fast.duckdb"
    corrupt_csv = tmp_path / "corrupted_hour.csv"

    # Create a corrupted CSV (missing required columns such as 'cnt')
    corrupted_df = pd.DataFrame({
        "instant": [1, 2],
        "dteday": ["2011-01-01", "2011-01-01"],
        "hr": [0, 1],
    })
    corrupted_df.to_csv(corrupt_csv, index=False)

    with pytest.raises(SchemaValidationError):
        load_raw_data(csv_path=str(corrupt_csv), db_path=str(test_db), validate=True)


def test_load_raw_data_custom_table_name(tmp_path):
    """Verify that loading supports a custom target table name in DuckDB."""
    test_db = tmp_path / "custom.duckdb"
    custom_table = "custom_hourly_table"

    load_raw_data(
        csv_path=str(FIXTURE_PATH),
        db_path=str(test_db),
        table_name=custom_table,
        validate=True,
    )

    con = duckdb.connect(str(test_db))
    try:
        tables = [t[0] for t in con.execute("SHOW TABLES").fetchall()]
        assert custom_table in tables
    finally:
        con.close()
