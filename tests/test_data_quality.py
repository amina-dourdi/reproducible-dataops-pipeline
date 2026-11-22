"""
Tests de validation de la qualité des données (validate_schema.py)
Projet : Reproducible DataOps Pipeline with Versioning and Rollback
Responsable : Amina (Phase 3 - Tâche A7)
"""

import sys
from pathlib import Path
import pytest
import pandas as pd

# Ajout de la racine du projet au sys.path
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
    """Fixture retournant une copie fraîche du jeu de test valide."""
    return pd.read_csv(FIXTURE_PATH)


# ==============================================================================
# 1. Tests sur données valides (Cas Passants)
# ==============================================================================

def test_validate_dataset_on_valid_fixture(sample_dataframe):
    """Vérifie que le dataset de test valide passe l'ensemble des validations avec succès."""
    is_valid = validate_dataset(sample_dataframe, strict=True)
    assert is_valid is True


def test_validate_business_rule_valid_data(sample_dataframe):
    """Vérifie que la règle cnt == casual + registered est vérifiée sur 100% des lignes de test."""
    ok, errors = validate_business_rule(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


def test_validate_required_columns_valid_data(sample_dataframe):
    """Vérifie la conformité de l'ensemble des 17 colonnes obligatoires."""
    ok, errors = validate_required_columns(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


def test_validate_no_nulls_valid_data(sample_dataframe):
    """Vérifie l'absence de valeurs nulles sur les colonnes clés du jeu de test."""
    ok, errors = validate_no_nulls(sample_dataframe)
    assert ok is True
    assert len(errors) == 0


# ==============================================================================
# 2. Tests de robustesse et Détection d'Anomalies (Fail-Fast)
# ==============================================================================

def test_business_rule_violation_detected(sample_dataframe):
    """
    Règle métier : cnt doit être égal à casual + registered.
    Vérifie qu'une altération de cnt est immédiatement détectée et lève une exception.
    """
    corrupted_df = sample_dataframe.copy()
    # Injection d'une anomalie volontaire sur la première ligne (cnt faux)
    corrupted_df.loc[0, "cnt"] = corrupted_df.loc[0, "casual"] + corrupted_df.loc[0, "registered"] + 999

    # Contrôle de la fonction unitaire
    ok, errors = validate_business_rule(corrupted_df)
    assert ok is False
    assert len(errors) == 1
    assert "Règle métier violée" in errors[0]

    # Contrôle du Fail-Fast dans le validateur global
    with pytest.raises(SchemaValidationError) as exc_info:
        validate_dataset(corrupted_df, strict=True)
    assert "Règle métier violée" in str(exc_info.value)


def test_missing_required_column_raises_error(sample_dataframe):
    """Vérifie qu'une colonne obligatoire manquante est interceptée."""
    corrupted_df = sample_dataframe.drop(columns=["registered"])

    ok, errors = validate_required_columns(corrupted_df)
    assert ok is False
    assert "registered" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_critical_column_with_null_raises_error(sample_dataframe):
    """Vérifie qu'une valeur nulle sur une clé critique ('instant' ou 'dteday') lève une exception."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "instant"] = None

    ok, errors = validate_no_nulls(corrupted_df)
    assert ok is False
    assert "instant" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_hour_out_of_bounds_detected(sample_dataframe):
    """Vérifie que l'heure doit être comprise entre 0 et 23."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "hr"] = 25  # Heure invalide

    ok, errors = validate_column_ranges(corrupted_df)
    assert ok is False
    assert "hr" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)


def test_negative_rental_count_rejected(sample_dataframe):
    """Vérifie qu'un nombre de locations négatif est rejeté."""
    corrupted_df = sample_dataframe.copy()
    corrupted_df.loc[0, "casual"] = -10

    ok, errors = validate_column_ranges(corrupted_df)
    assert ok is False
    assert "casual" in errors[0]

    with pytest.raises(SchemaValidationError):
        validate_dataset(corrupted_df, strict=True)
