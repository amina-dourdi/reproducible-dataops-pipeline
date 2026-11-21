"""
Module de chargement des données dans DuckDB
Projet : Reproducible DataOps Pipeline with Versioning and Rollback
Responsable : Amina (Phase 2)
"""

import os
import sys
import argparse
import logging
from pathlib import Path
import pandas as pd
import duckdb
from dotenv import load_dotenv

# Permettre l'exécution directe du script (ajoute la racine du projet à sys.path)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from ingestion.validate_schema import validate_dataset, SchemaValidationError
except ModuleNotFoundError:
    from validate_schema import validate_dataset, SchemaValidationError

# Chargement des variables d'environnement (.env)
load_dotenv()

# Configuration du logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Valeurs par défaut depuis l'environnement ou chemins standards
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
    Lit un fichier CSV brut, valide son schéma et l'insère dans DuckDB.

    Args:
        csv_path: Chemin vers le fichier CSV source.
        db_path: Chemin vers le fichier de base DuckDB.
        table_name: Nom de la table cible dans DuckDB.
        validate: Exécuter la validation de schéma avant l'insertion.

    Returns:
        int: Nombre de lignes chargées avec succès dans DuckDB.

    Raises:
        FileNotFoundError: Si le fichier CSV n'existe pas.
        SchemaValidationError: Si les données ne respectent pas le schéma.
    """
    csv_file = Path(csv_path)
    if not csv_file.exists():
        raise FileNotFoundError(
            f"Fichier de données introuvable : '{csv_file.resolve()}'. "
            "Assurez-vous que le dataset a été placé dans data/raw/hour.csv."
        )

    logger.info(f"Lecture du fichier source : {csv_file.resolve()}")
    df = pd.read_csv(csv_file)
    row_count = len(df)
    logger.info(f"Données lues : {row_count} lignes et {len(df.columns)} colonnes.")

    # Étape de validation de schéma (Data Quality Gate)
    if validate:
        logger.info("Exécution de la validation de schéma et des règles métier...")
        validate_dataset(df, strict=True)

    # Préparation du répertoire de la base DuckDB
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Connexion à la base DuckDB : {db_file.resolve()}")
    con = duckdb.connect(str(db_file))

    try:
        # Création ou remplacement de la table brute avec DuckDB
        logger.info(f"Insertion des données dans la table '{table_name}'...")
        con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM df")

        # Contrôle d'insertion
        inserted_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        logger.info(f" Chargement réussi dans DuckDB : {inserted_count} lignes insérées dans '{table_name}'.")

        return inserted_count
    finally:
        con.close()
        logger.info("Connexion DuckDB fermée proprement.")


def main():
    parser = argparse.ArgumentParser(description="Ingestion et chargement des données brutes dans DuckDB.")
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_RAW_DATA_PATH,
        help=f"Chemin du CSV brut (défaut : {DEFAULT_RAW_DATA_PATH})",
    )
    parser.add_argument(
        "--db",
        type=str,
        default=DEFAULT_DUCKDB_PATH,
        help=f"Chemin de la base DuckDB (défaut : {DEFAULT_DUCKDB_PATH})",
    )
    parser.add_argument(
        "--table",
        type=str,
        default=DEFAULT_TABLE_NAME,
        help=f"Nom de la table DuckDB (défaut : {DEFAULT_TABLE_NAME})",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Désactiver la validation stricte du schéma (non recommandé en production)",
    )

    args = parser.parse_args()

    try:
        total = load_raw_data(
            csv_path=args.input,
            db_path=args.db,
            table_name=args.table,
            validate=not args.no_validate,
        )
        print(f"\n[SUCCÈS] Ingestion terminée : {total} lignes chargées dans {args.db} -> table '{args.table}'.")
    except Exception as e:
        logger.error(f"[ÉCHEC] Erreur lors de l'ingestion : {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
