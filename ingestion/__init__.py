"""
Ingestion Package - Reproducible DataOps Pipeline
Schema validation and raw data loading into DuckDB.
"""

from ingestion.validate_schema import (
    validate_dataset,
    validate_required_columns,
    validate_no_nulls,
    validate_business_rule,
    SchemaValidationError,
    EXPECTED_COLUMNS,
)
from ingestion.load_data import load_raw_data

__all__ = [
    "validate_dataset",
    "validate_required_columns",
    "validate_no_nulls",
    "validate_business_rule",
    "SchemaValidationError",
    "EXPECTED_COLUMNS",
    "load_raw_data",
]
