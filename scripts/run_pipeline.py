"""
Main DataOps Pipeline Orchestrator
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 4 - Task A8)

Executes the full pipeline end-to-end in a reproducible sequence:
  1. Raw data ingestion & schema validation (Python -> DuckDB)
  2. Analytical SQL transformations (dbt run)
  3. SQL data quality checks (dbt test)
  4. Python unit and data contract tests (pytest)
"""

import os
import sys
import time
import shutil
import logging
import argparse
import subprocess
from pathlib import Path
from dotenv import load_dotenv

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.load_data import load_raw_data

# Load environment variables (.env)
load_dotenv(PROJECT_ROOT / ".env")

# Logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def get_dbt_executable() -> str:
    """Locate the dbt executable in the active virtual environment or system PATH."""
    venv_dbt = Path(sys.executable).parent / ("dbt.exe" if os.name == "nt" else "dbt")
    if venv_dbt.exists():
        return str(venv_dbt)
    system_dbt = shutil.which("dbt")
    if system_dbt:
        return system_dbt
    raise FileNotFoundError(
        "The 'dbt' executable was not found. Make sure 'dbt-duckdb' is installed in your venv."
    )


def run_command(cmd: list[str], cwd: Path, env: dict[str, str], step_name: str) -> None:
    """Run a system command and raise an error if exit code != 0 (Fail-Fast)."""
    logger.info(f"Running command: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(cwd), env=env)
    if result.returncode != 0:
        raise RuntimeError(f"Step '{step_name}' failed (exit code: {result.returncode}).")


def print_banner(title: str) -> None:
    """Print a formatted banner to separate pipeline stages."""
    separator = "=" * 70
    print(f"\n{separator}\n  {title}\n{separator}")


def run_pipeline(
    raw_data_path: Path,
    duckdb_path: Path,
    skip_dbt: bool = False,
    skip_pytest: bool = False,
) -> None:
    """Orchestrate the 4 DataOps pipeline stages with immediate stop on failure."""
    start_time = time.time()
    dbt_dir = PROJECT_ROOT / "dbt_project"

    # Prepare shared environment (points dbt to the same DuckDB database used by ingestion)
    pipeline_env = os.environ.copy()
    pipeline_env["DBT_DUCKDB_PATH"] = str(duckdb_path.resolve())

    # --------------------------------------------------------------------------
    # STEP 1: Raw Data Ingestion & Schema Validation (Python -> DuckDB)
    # --------------------------------------------------------------------------
    print_banner("STEP 1/4: Ingestion & Schema Validation (Python -> DuckDB)")
    loaded_rows = load_raw_data(
        csv_path=str(raw_data_path),
        db_path=str(duckdb_path),
        table_name="raw_bike_hour",
        validate=True,
    )
    logger.info(f"Step 1 completed: {loaded_rows} rows loaded into '{duckdb_path}'.")

    # --------------------------------------------------------------------------
    # STEP 2 & 3: dbt Transformations and Tests (dbt run + dbt test)
    # --------------------------------------------------------------------------
    if not skip_dbt:
        dbt_exe = get_dbt_executable()

        print_banner("STEP 2/4: Analytical SQL Transformations (dbt run)")
        run_command(
            cmd=[dbt_exe, "run", "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="dbt run",
        )
        logger.info("Step 2 completed: dbt models built successfully.")

        print_banner("STEP 3/4: SQL Data Quality Checks (dbt test)")
        run_command(
            cmd=[dbt_exe, "test", "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="dbt test",
        )
        logger.info("Step 3 completed: all dbt tests passed.")
    else:
        logger.warning("dbt steps skipped (--skip-dbt).")

    # --------------------------------------------------------------------------
    # STEP 4: Python Unit Tests (pytest)
    # --------------------------------------------------------------------------
    if not skip_pytest:
        print_banner("STEP 4/4: Python Unit & Data Quality Tests (pytest)")
        run_command(
            cmd=[sys.executable, "-m", "pytest", "tests/", "-v"],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="pytest",
        )
        logger.info("Step 4 completed: all pytest tests passed.")
    else:
        logger.warning("pytest step skipped (--skip-pytest).")

    elapsed = time.time() - start_time
    print_banner(f"PIPELINE COMPLETED SUCCESSFULLY in {elapsed:.2f}s")


def main() -> None:
    default_csv = PROJECT_ROOT / os.getenv("RAW_DATA_PATH", "data/raw/hour.csv")
    default_db = PROJECT_ROOT / os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")

    parser = argparse.ArgumentParser(description="Run the full DataOps pipeline end-to-end.")
    parser.add_argument("--input", type=Path, default=default_csv, help="Path to raw CSV file.")
    parser.add_argument("--db", type=Path, default=default_db, help="Path to DuckDB database.")
    parser.add_argument("--skip-dbt", action="store_true", help="Skip dbt run and dbt test steps.")
    parser.add_argument("--skip-pytest", action="store_true", help="Skip pytest step.")

    args = parser.parse_args()

    try:
        run_pipeline(
            raw_data_path=args.input,
            duckdb_path=args.db,
            skip_dbt=args.skip_dbt,
            skip_pytest=args.skip_pytest,
        )
    except Exception as exc:
        logger.error(f"\n[PIPELINE FAILED] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
