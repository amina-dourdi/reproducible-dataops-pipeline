"""
DuckDB Data Loading Module
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 2)
"""

import os
import sys
import argparse
import logging
from pathlib import Path
import pandas as pd
import duckdb
from dotenv import load_dotenv

# Allow direct script execution (add project root to sys.path)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from ingestion.validate_schema import validate_dataset, SchemaValidationError
except ModuleNotFoundError:
    from validate_schema import validate_dataset, SchemaValidationError

# Load environment variables (.env)
load_dotenv()

# Logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Default values from environment or standard project paths
DEFAULT_RAW_DATA_PATH = os.getenv("RAW_DATA_PATH", "data/raw/hour.csv")
DEFAULT_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")
DEFAULT_TABLE_NAME = "raw_bike_hour"


def load_raw_data(
    csv_path: str = DEFAULT_RAW_DATA_PATH,
    db_path: str = DEFAULT_DUCKDB_PATH,
    table_name: str = DEFAULT_TABLE_NAME,
    validate: bool = True,
) -> int:
    """
    Read a raw CSV file, validate its schema, and load it into DuckDB.

    Args:
        csv_path: Path to the source CSV file.
        db_path: Path to the DuckDB database file.
        table_name: Target table name in DuckDB.
        validate: Whether to run schema validation before loading.

    Returns:
        int: Number of rows successfully loaded into DuckDB.

    Raises:
        FileNotFoundError: If the CSV file does not exist.
        SchemaValidationError: If the data violates the schema contract.
    """
    csv_file = Path(csv_path)
    if not csv_file.exists():
        raise FileNotFoundError(
            f"Data file not found: '{csv_file.resolve()}'. "
            "Make sure the dataset is placed in data/raw/hour.csv."
        )

    logger.info(f"Reading source file: {csv_file.resolve()}")
    df = pd.read_csv(csv_file)
    row_count = len(df)
    logger.info(f"Data loaded: {row_count} rows and {len(df.columns)} columns.")

    # Schema validation step (Data Quality Gate)
    if validate:
        logger.info("Running schema and business rule validation...")
        validate_dataset(df, strict=True)

    # Ensure DuckDB parent directory exists
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Connecting to DuckDB database: {db_file.resolve()}")
    con = duckdb.connect(str(db_file))

    try:
        # Create or replace the raw table in DuckDB
        logger.info(f"Inserting data into table '{table_name}'...")
        con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM df")

        # Verify inserted row count
        inserted_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        logger.info(f"DuckDB load succeeded: {inserted_count} rows inserted into '{table_name}'.")

        return inserted_count
    finally:
        con.close()
        logger.info("DuckDB connection closed cleanly.")


def main():
    parser = argparse.ArgumentParser(description="Ingest and load raw CSV data into DuckDB.")
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_RAW_DATA_PATH,
        help=f"Path to raw CSV file (default: {DEFAULT_RAW_DATA_PATH})",
    )
    parser.add_argument(
        "--db",
        type=str,
        default=DEFAULT_DUCKDB_PATH,
        help=f"Path to DuckDB database (default: {DEFAULT_DUCKDB_PATH})",
    )
    parser.add_argument(
        "--table",
        type=str,
        default=DEFAULT_TABLE_NAME,
        help=f"Target DuckDB table name (default: {DEFAULT_TABLE_NAME})",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Disable strict schema validation (not recommended in production)",
    )

    args = parser.parse_args()

    try:
        total = load_raw_data(
            csv_path=args.input,
            db_path=args.db,
            table_name=args.table,
            validate=not args.no_validate,
        )
        print(f"\n[SUCCESS] Ingestion complete: {total} rows loaded into {args.db} -> table '{args.table}'.")
    except Exception as e:
        logger.error(f"[FAILED] Ingestion error: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
