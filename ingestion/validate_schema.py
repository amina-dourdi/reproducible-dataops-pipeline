"""
Module de validation du schéma et des règles qualité (Data Contracts)
Projet : Reproducible DataOps Pipeline with Versioning and Rollback
Responsable : Amina (Phase 2)
"""

import logging
from typing import List, Tuple, Dict, Any
import pandas as pd

# Configuration du logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Colonnes obligatoires attendues dans le fichier hour.csv (UCI Bike Sharing)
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

# Colonnes clés ne devant contenir aucune valeur nulle
CRITICAL_NOT_NULL_COLUMNS = [
    "instant",
    "dteday",
    "hr",
    "casual",
    "registered",
    "cnt",
]

# Bornes valides des variables métier et physiques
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
    """Exception levée lorsqu'un jeu de données viole le schéma ou les contrats de données."""
    pass


def validate_required_columns(df: pd.DataFrame, expected_columns: List[str] = EXPECTED_COLUMNS) -> Tuple[bool, List[str]]:
    """Vérifie que toutes les colonnes obligatoires sont présentes dans le DataFrame."""
    missing = [col for col in expected_columns if col not in df.columns]
    if missing:
        msg = f"Colonnes obligatoires manquantes : {missing}"
        logger.error(msg)
        return False, [msg]
    logger.info("Validation des colonnes obligatoires : OK (17/17 colonnes présentes).")
    return True, []


def validate_no_nulls(df: pd.DataFrame, critical_columns: List[str] = CRITICAL_NOT_NULL_COLUMNS) -> Tuple[bool, List[str]]:
    """Vérifie l'absence de valeurs nulles sur les colonnes clés."""
    errors = []
    for col in critical_columns:
        if col in df.columns:
            null_count = df[col].isnull().sum()
            if null_count > 0:
                msg = f"La colonne critique '{col}' contient {null_count} valeur(s) nulle(s)."
                logger.error(msg)
                errors.append(msg)
    
    if errors:
        return False, errors
    logger.info(f"Validation des valeurs nulles : OK (aucune valeur manquante sur les colonnes critiques).")
    return True, []


def validate_column_ranges(df: pd.DataFrame, ranges: Dict[str, Tuple[Any, Any]] = COLUMN_RANGES) -> Tuple[bool, List[str]]:
    """Vérifie que les valeurs numériques respectent les plages de validité définies."""
    errors = []
    for col, (min_val, max_val) in ranges.items():
        if col in df.columns:
            out_of_bounds = df[(df[col] < min_val) | (df[col] > max_val)]
            if len(out_of_bounds) > 0:
                msg = (
                    f"La colonne '{col}' contient {len(out_of_bounds)} valeur(s) hors bornes "
                    f"[{min_val}, {max_val}]. Exemple(s) : {out_of_bounds[col].head(3).tolist()}"
                )
                logger.error(msg)
                errors.append(msg)
    
    # Vérification des volumes positifs
    for count_col in ["casual", "registered", "cnt"]:
        if count_col in df.columns:
            negatives = df[df[count_col] < 0]
            if len(negatives) > 0:
                msg = f"La colonne '{count_col}' contient {len(negatives)} valeur(s) négative(s)."
                logger.error(msg)
                errors.append(msg)

    if errors:
        return False, errors
    logger.info("Validation des plages de valeurs numériques : OK.")
    return True, []


def validate_business_rule(df: pd.DataFrame) -> Tuple[bool, List[str]]:
    """
    Vérifie la règle métier cardinale :
    cnt == casual + registered
    """
    if not all(col in df.columns for col in ["casual", "registered", "cnt"]):
        msg = "Impossible de valider la règle métier : colonnes casual, registered ou cnt absentes."
        logger.error(msg)
        return False, [msg]

    computed_cnt = df["casual"] + df["registered"]
    discrepancies = df[df["cnt"] != computed_cnt]
    nb_violations = len(discrepancies)

    if nb_violations > 0:
        msg = f"Règle métier violée : {nb_violations} ligne(s) ont cnt != casual + registered."
        logger.error(msg)
        return False, [msg]

    logger.info("Validation de la règle métier (cnt == casual + registered) : OK (100% conforme).")
    return True, []


def validate_dataset(df: pd.DataFrame, strict: bool = True) -> bool:
    """
    Orchestre l'ensemble des validations de schéma et de qualité de données.
    
    Args:
        df: DataFrame Pandas à valider.
        strict: Si True, lève une SchemaValidationError au premier échec (Fail-Fast).
        
    Returns:
        bool: True si toutes les validations passent.
        
    Raises:
        SchemaValidationError: Si une validation échoue et que strict=True.
    """
    logger.info(f"Démarrage de la validation du dataset ({len(df)} lignes)...")
    all_errors = []

    # 1. Vérification des colonnes requises
    ok_cols, err_cols = validate_required_columns(df)
    all_errors.extend(err_cols)

    # 2. Vérification de l'absence de nulls sur colonnes critiques
    ok_nulls, err_nulls = validate_no_nulls(df)
    all_errors.extend(err_nulls)

    # 3. Vérification des plages autorisées
    ok_ranges, err_ranges = validate_column_ranges(df)
    all_errors.extend(err_ranges)

    # 4. Vérification de la règle métier
    ok_rule, err_rule = validate_business_rule(df)
    all_errors.extend(err_rule)

    if all_errors:
        error_summary = "\n - " + "\n - ".join(all_errors)
        if strict:
            raise SchemaValidationError(f"Échec de validation du schéma de données :{error_summary}")
        logger.warning(f"Validation échouée avec avertissements :{error_summary}")
        return False

    logger.info(" Validation complète du schéma réussie avec succès.")
    return True
