"""
Schema Validation and Data Quality Contracts Module
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 2)
"""

import logging
from typing import List, Tuple, Dict, Any
import pandas as pd

# Logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Required columns expected in hour.csv (UCI Bike Sharing dataset)
EXPECTED_COLUMNS = [
    "instant",
    "dteday",
    "season",
    "yr",
    "mnth",
    "hr",
    "holiday",
    "weekday",
    "workingday",
    "weathersit",
    "temp",
    "atemp",
    "hum",
    "windspeed",
    "casual",
    "registered",
    "cnt",
]

# Critical columns that must not contain any null values
CRITICAL_NOT_NULL_COLUMNS = [
    "instant",
    "dteday",
    "hr",
    "casual",
    "registered",
    "cnt",
]

# Valid bounds for business and physical variables
COLUMN_RANGES = {
    "hr": (0, 23),
    "season": (1, 4),
    "mnth": (1, 12),
    "holiday": (0, 1),
    "weekday": (0, 6),
    "workingday": (0, 1),
    "weathersit": (1, 4),
    "temp": (0.0, 1.0),
    "atemp": (0.0, 1.0),
    "hum": (0.0, 1.0),
    "windspeed": (0.0, 1.0),
}


class SchemaValidationError(Exception):
    """Exception raised when a dataset violates the schema or data contracts."""
    pass


def validate_required_columns(df: pd.DataFrame, expected_columns: List[str] = EXPECTED_COLUMNS) -> Tuple[bool, List[str]]:
    """Verify that all required columns are present in the DataFrame."""
    missing = [col for col in expected_columns if col not in df.columns]
    if missing:
        msg = f"Missing required columns: {missing}"
        logger.error(msg)
        return False, [msg]
    logger.info("Required columns validation: OK (17/17 columns present).")
    return True, []


def validate_no_nulls(df: pd.DataFrame, critical_columns: List[str] = CRITICAL_NOT_NULL_COLUMNS) -> Tuple[bool, List[str]]:
    """Verify that critical columns contain no null values."""
    errors = []
    for col in critical_columns:
        if col in df.columns:
            null_count = df[col].isnull().sum()
            if null_count > 0:
                msg = f"Critical column '{col}' contains {null_count} null value(s)."
                logger.error(msg)
                errors.append(msg)

    if errors:
        return False, errors
    logger.info("Null values validation: OK (no missing values in critical columns).")
    return True, []


def validate_column_ranges(df: pd.DataFrame, ranges: Dict[str, Tuple[Any, Any]] = COLUMN_RANGES) -> Tuple[bool, List[str]]:
    """Verify that numeric values fall within the defined valid bounds."""
    errors = []
    for col, (min_val, max_val) in ranges.items():
        if col in df.columns:
            out_of_bounds = df[(df[col] < min_val) | (df[col] > max_val)]
            if len(out_of_bounds) > 0:
                msg = (
                    f"Column '{col}' contains {len(out_of_bounds)} out-of-bounds value(s) "
                    f"[{min_val}, {max_val}]. Sample(s): {out_of_bounds[col].head(3).tolist()}"
                )
                logger.error(msg)
                errors.append(msg)

    # Check non-negative rental counts
    for count_col in ["casual", "registered", "cnt"]:
        if count_col in df.columns:
            negatives = df[df[count_col] < 0]
            if len(negatives) > 0:
                msg = f"Column '{count_col}' contains {len(negatives)} negative value(s)."
                logger.error(msg)
                errors.append(msg)

    if errors:
        return False, errors
    logger.info("Numeric ranges validation: OK.")
    return True, []


def validate_business_rule(df: pd.DataFrame) -> Tuple[bool, List[str]]:
    """
    Verify the core business rule:
    cnt == casual + registered
    """
    if not all(col in df.columns for col in ["casual", "registered", "cnt"]):
        msg = "Cannot validate business rule: columns casual, registered, or cnt are missing."
        logger.error(msg)
        return False, [msg]

    computed_cnt = df["casual"] + df["registered"]
    discrepancies = df[df["cnt"] != computed_cnt]
    nb_violations = len(discrepancies)

    if nb_violations > 0:
        msg = f"Business rule violated: {nb_violations} row(s) have cnt != casual + registered."
        logger.error(msg)
        return False, [msg]

    logger.info("Business rule validation (cnt == casual + registered): OK (100% compliant).")
    return True, []


def validate_dataset(df: pd.DataFrame, strict: bool = True) -> bool:
    """
    Run all schema and data quality validations.

    Args:
        df: Pandas DataFrame to validate.
        strict: If True, raises SchemaValidationError on failure (Fail-Fast).

    Returns:
        bool: True if all validations pass.

    Raises:
        SchemaValidationError: If any validation fails and strict=True.
    """
    logger.info(f"Starting dataset validation ({len(df)} rows)...")
    all_errors = []

    # 1. Check required columns
    ok_cols, err_cols = validate_required_columns(df)
    all_errors.extend(err_cols)

    # 2. Check for nulls in critical columns
    ok_nulls, err_nulls = validate_no_nulls(df)
    all_errors.extend(err_nulls)

    # 3. Check numeric bounds
    ok_ranges, err_ranges = validate_column_ranges(df)
    all_errors.extend(err_ranges)

    # 4. Check core business rule
    ok_rule, err_rule = validate_business_rule(df)
    all_errors.extend(err_rule)

    if all_errors:
        error_summary = "\n - " + "\n - ".join(all_errors)
        if strict:
            raise SchemaValidationError(f"Data schema validation failed:{error_summary}")
        logger.warning(f"Validation failed with warnings:{error_summary}")
        return False

    logger.info("Full schema validation completed successfully.")
    return True
