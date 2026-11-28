"""
Orchestrateur Principal du Pipeline DataOps
Projet : Reproducible DataOps Pipeline with Versioning and Rollback
Responsable : Amina (Phase 4 - Tâche A8)

Exécute de bout en bout et de manière reproductible :
  1. Ingestion des données brutes & validation du schéma (Python -> DuckDB)
  2. Transformations analytiques SQL (dbt run)
  3. Contrôles qualité SQL (dbt test)
  4. Tests unitaires et d'intégrité Python (pytest)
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

# Ajout de la racine du projet au sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.load_data import load_raw_data

# Chargement des variables d'environnement (.env)
load_dotenv(PROJECT_ROOT / ".env")

# Configuration du logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def get_dbt_executable() -> str:
    """Localise l'exécutable dbt dans l'environnement virtuel courant ou dans le PATH."""
    venv_dbt = Path(sys.executable).parent / ("dbt.exe" if os.name == "nt" else "dbt")
    if venv_dbt.exists():
        return str(venv_dbt)
    system_dbt = shutil.which("dbt")
    if system_dbt:
        return system_dbt
    raise FileNotFoundError(
        "L'exécutable 'dbt' est introuvable. Vérifiez que 'dbt-duckdb' est installé dans votre venv."
    )


def run_command(cmd: list[str], cwd: Path, env: dict[str, str], step_name: str) -> None:
    """Exécute une commande système et lève une erreur si le code de sortie != 0 (Fail-Fast)."""
    logger.info(f"Commande exécutée : {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(cwd), env=env)
    if result.returncode != 0:
        raise RuntimeError(f"Échec à l'étape '{step_name}' (code de sortie : {result.returncode}).")


def print_banner(title: str) -> None:
    """Affiche une bannière lisible pour séparer les étapes du pipeline."""
    separator = "=" * 70
    print(f"\n{separator}\n  {title}\n{separator}")


def run_pipeline(
    raw_data_path: Path,
    duckdb_path: Path,
    skip_dbt: bool = False,
    skip_pytest: bool = False,
) -> None:
    """Orchestre les 4 étapes du pipeline DataOps avec arrêt immédiat en cas d'erreur."""
    start_time = time.time()
    dbt_dir = PROJECT_ROOT / "dbt_project"

    # Préparation de l'environnement partagé (connecte dbt à la même base DuckDB que l'ingestion)
    pipeline_env = os.environ.copy()
    pipeline_env["DBT_DUCKDB_PATH"] = str(duckdb_path.resolve())

    # --------------------------------------------------------------------------
    # ÉTAPE 1 : Ingestion & Validation du schéma Python -> DuckDB
    # --------------------------------------------------------------------------
    print_banner("ÉTAPE 1/4 : Ingestion & Validation du Schéma (Python -> DuckDB)")
    loaded_rows = load_raw_data(
        csv_path=str(raw_data_path),
        db_path=str(duckdb_path),
        table_name="raw_bike_hour",
        validate=True,
    )
    logger.info(f"Étape 1 terminée : {loaded_rows} lignes chargées dans '{duckdb_path}'.")

    # --------------------------------------------------------------------------
    # ÉTAPE 2 & 3 : Transformations et Tests dbt (dbt run + dbt test)
    # --------------------------------------------------------------------------
    if not skip_dbt:
        dbt_exe = get_dbt_executable()

        print_banner("ÉTAPE 2/4 : Transformations Analytiques SQL (dbt run)")
        run_command(
            cmd=[dbt_exe, "run", "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="dbt run",
        )
        logger.info("Étape 2 terminée : Modèles dbt exécutés avec succès.")

        print_banner("ÉTAPE 3/4 : Contrôles Qualité SQL (dbt test)")
        run_command(
            cmd=[dbt_exe, "test", "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="dbt test",
        )
        logger.info("Étape 3 terminée : Tous les tests dbt sont passés.")
    else:
        logger.warning("Étapes dbt ignorées (--skip-dbt).")

    # --------------------------------------------------------------------------
    # ÉTAPE 4 : Tests Unitaires Python (pytest)
    # --------------------------------------------------------------------------
    if not skip_pytest:
        print_banner("ÉTAPE 4/4 : Tests Unitaires & Qualité Python (pytest)")
        run_command(
            cmd=[sys.executable, "-m", "pytest", "tests/", "-v"],
            cwd=PROJECT_ROOT,
            env=pipeline_env,
            step_name="pytest",
        )
        logger.info("Étape 4 terminée : Tous les tests pytest sont passés.")
    else:
        logger.warning("Étape pytest ignorée (--skip-pytest).")

    elapsed = time.time() - start_time
    print_banner(f"PIPELINE TERMINÉ AVEC SUCCÈS en {elapsed:.2f}s")


def main() -> None:
    default_csv = PROJECT_ROOT / os.getenv("RAW_DATA_PATH", "data/raw/hour.csv")
    default_db = PROJECT_ROOT / os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")

    parser = argparse.ArgumentParser(description="Exécute le pipeline DataOps complet de bout en bout.")
    parser.add_argument("--input", type=Path, default=default_csv, help="Chemin vers le CSV brut.")
    parser.add_argument("--db", type=Path, default=default_db, help="Chemin vers la base DuckDB.")
    parser.add_argument("--skip-dbt", action="store_true", help="Ignorer les étapes dbt run et dbt test.")
    parser.add_argument("--skip-pytest", action="store_true", help="Ignorer l'étape pytest.")

    args = parser.parse_args()

    try:
        run_pipeline(
            raw_data_path=args.input,
            duckdb_path=args.db,
            skip_dbt=args.skip_dbt,
            skip_pytest=args.skip_pytest,
        )
    except Exception as exc:
        logger.error(f"\n[ÉCHEC DU PIPELINE] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
