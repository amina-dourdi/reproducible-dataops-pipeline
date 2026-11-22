"""
Tests unitaires pour le module d'ingestion (load_data.py)
Projet : Reproducible DataOps Pipeline with Versioning and Rollback
Responsable : Amina (Phase 3 - Tâche A6)
"""

import sys
from pathlib import Path
import pytest
import pandas as pd
import duckdb

# Ajout de la racine du projet au sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.load_data import load_raw_data
from ingestion.validate_schema import SchemaValidationError

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "sample_hour.csv"


def test_fixture_file_exists():
    """Vérifie que le jeu de données d'échantillon (fixture) existe et est non vide."""
    assert FIXTURE_PATH.exists(), f"La fixture '{FIXTURE_PATH}' est introuvable."
    df = pd.read_csv(FIXTURE_PATH)
    assert len(df) > 0, "La fixture ne doit pas être vide."
    assert len(df.columns) == 17, "La fixture doit contenir exactement les 17 colonnes attendues."


def test_load_raw_data_success(tmp_path):
    """
    Vérifie le chargement complet d'un fichier valide dans une base DuckDB temporaire.
    Contrôle que le nombre de lignes retourné et présent dans la base correspond à la fixture.
    """
    test_db = tmp_path / "test_bike_sharing.duckdb"
    table_name = "test_raw_bike_hour"

    # Exécution de l'ingestion
    total_loaded = load_raw_data(
        csv_path=str(FIXTURE_PATH),
        db_path=str(test_db),
        table_name=table_name,
        validate=True,
    )

    # Vérification du retour de fonction
    assert total_loaded == 25, f"25 lignes attendues, {total_loaded} retournées."
    assert test_db.exists(), "Le fichier DuckDB temporaire aurait dû être créé."

    # Vérification directe dans la base DuckDB
    con = duckdb.connect(str(test_db))
    try:
        count_in_db = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        assert count_in_db == 25, f"Nombre de lignes dans DuckDB ({count_in_db}) != 25."

        # Vérification des colonnes créées (c[1] correspond au nom de colonne dans PRAGMA table_info)
        cols = [c[1] for c in con.execute(f"PRAGMA table_info('{table_name}')").fetchall()]
        assert "instant" in cols
        assert "casual" in cols
        assert "registered" in cols
        assert "cnt" in cols
    finally:
        con.close()


def test_load_raw_data_file_not_found(tmp_path):
    """Vérifie qu'une exception FileNotFoundError est levée si le fichier source n'existe pas."""
    test_db = tmp_path / "test.duckdb"
    fake_csv = tmp_path / "non_existent_dataset.csv"

    with pytest.raises(FileNotFoundError) as exc_info:
        load_raw_data(csv_path=str(fake_csv), db_path=str(test_db))

    assert "Fichier de données introuvable" in str(exc_info.value)


def test_load_raw_data_schema_failure_aborts_insertion(tmp_path):
    """
    Vérifie le principe DataOps du Fail-Fast :
    Si les données violent le schéma, l'ingestion échoue et aucune donnée n'est insérée.
    """
    test_db = tmp_path / "fail_fast.duckdb"
    corrupt_csv = tmp_path / "corrupted_hour.csv"

    # Création d'un CSV corrompu (colonne manquante 'cnt')
    corrupted_df = pd.DataFrame({
        "instant": [1, 2],
        "dteday": ["2011-01-01", "2011-01-01"],
        "hr": [0, 1]
    })
    corrupted_df.to_csv(corrupt_csv, index=False)

    with pytest.raises(SchemaValidationError):
        load_raw_data(csv_path=str(corrupt_csv), db_path=str(test_db), validate=True)


def test_load_raw_data_custom_table_name(tmp_path):
    """Vérifie que le chargement accepte un nom de table personnalisé dans DuckDB."""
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
