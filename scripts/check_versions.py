"""Report the current state of the project for reproducibility checks.

Display the Git branch, latest commit, and uncommitted changes.
Show the expected dataset checksum from DVC and its local tracking status.
Report the DuckDB file path, whether it exists, and its size.

This script does not run the pipeline or modify any data. It does not
verify which code or dataset version was used to build the existing database.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv


# Resolve the repository root from this script so Git and DVC run in the right directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent


# Run a command from the repository root and return its output or raise an error.
def run_command(*command: str) -> str:
    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"{' '.join(command)} a échoué : {details}")
    return result.stdout.strip()


# Report the current Git branch, latest commit, and uncommitted changes.
def show_git_version() -> None:
    print("\n=== Git ===")

    # Read the active branch and the latest commit's hash and message.
    branch = run_command("git", "branch", "--show-current")
    print(f"Branche : {branch or 'HEAD détachée'}")
    print(f"Commit : {run_command('git', 'rev-parse', 'HEAD')}")
    print(f"Message : {run_command('git', 'log', '-1', '--format=%s')}")

    # A commit hash does not include uncommitted changes; report them separately.
    changes = run_command("git", "status", "--short")
    print(f"Modifications locales :\n{changes}" if changes else "Dossier de travail propre.")


# Report the expected dataset checksum and check its local DVC status.
def show_dvc_version() -> None:
    print("\n=== DVC ===")

    pointer_path = PROJECT_ROOT / "data" / "raw" / "hour.csv.dvc"
    if not pointer_path.is_file():
        print("Fichier de suivi introuvable : data/raw/hour.csv.dvc")
        return

    # Read the expected checksum from the DVC pointer rather than recalculating it here.
    metadata = yaml.safe_load(pointer_path.read_text(encoding="utf-8"))
    dataset = metadata["outs"][0]
    print(f"Empreinte MD5 attendue de hour.csv : {dataset['md5']}")

    executable_name = "dvc.exe" if os.name == "nt" else "dvc"
    venv_dvc = Path(sys.executable).parent / executable_name
    dvc = str(venv_dvc) if venv_dvc.is_file() else shutil.which("dvc")

    if dvc is None:
        print("DVC introuvable : impossible de vérifier le statut local.")
        return

    # Check local DVC status only; this does not contact Backblaze or require credentials.
    print(run_command(dvc, "status", "data/raw/hour.csv.dvc"))


# Report the configured DuckDB path, whether the file exists, and its size.
def show_duckdb_status() -> None:
    print("\n=== DuckDB ===")

    # Use the same DUCKDB_PATH setting and default as the pipeline orchestrator.
    load_dotenv(PROJECT_ROOT / ".env")
    db_path = (PROJECT_ROOT / os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")).resolve()
    print(f"Chemin : {db_path}")

    # Read the file size without opening DuckDB. Its presence does not prove how it was built.
    if db_path.is_file():
        print(f"Base présente : {db_path.stat().st_size:,} octets")
    else:
        print("Base absente à ce chemin.")


if __name__ == "__main__":
    for check in (show_git_version, show_dvc_version, show_duckdb_status):
        try:
            check()
        except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError, yaml.YAMLError) as error:
            print(f"Vérification impossible : {error}", file=sys.stderr)
