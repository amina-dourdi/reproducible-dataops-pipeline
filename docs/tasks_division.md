# Plan de Projet et Répartition des Tâches (DataOps Pipeline)

> **Projet :** Reproducible DataOps Pipeline with Versioning and Rollback  
> **Équipe :** Amina & Firdawss  
> **Objectif :** Développer en binôme un pipeline DataOps reproductible, robuste, versionné (Git + DVC) et doté d'une procédure de rollback sécurisée.

---

## Sommaire

1. [Principes de Collaboration & Bonnes Pratiques Git](#1-principes-de-collaboration--bonnes-pratiques-git)
2. [Vue Globale des Rôles et Répartition (Matrice RACI)](#2-vue-globale-des-rôles-et-répartition-matrice-raci)
3. [Feuille de Route Détaillée Étape par Étape (Phases 1 à 6)](#3-feuille-de-route-détaillée-étape-par-étape-phases-1-à-6)
4. [Fiche de Tâches : Amina](#4-fiche-de-tâches--amina)
5. [Fiche de Tâches : Firdawss](#5-fiche-de-tâches--firdawss)
6. [Critères de Validation (Definition of Done)](#6-critères-de-validation-definition-of-done)
7. [Planning et Jalons Recommandés](#7-planning-et-jalons-recommandés)

---

## 1. Principes de Collaboration & Bonnes Pratiques Git

Pour éviter les conflits et travailler efficacement à deux sur le même dépôt :

### Stratégie de Branches (GitHub Flow)
- **`main`** : Branche protégée, toujours stable et testée. Ne jamais committer directement sur `main`.
- **Branches de travail par fonctionnalité :**
  - Amina : `feat/amina-ingestion-duckdb`, `feat/amina-pytest-validation`, `feat/amina-rollback`
  - Firdawss : `feat/firdawss-dvc-setup`, `feat/firdawss-dbt-models`, `feat/firdawss-ci-actions`
- **Revue croisée obligatoire (Pull Request) :**  
  Chaque fois qu'une fonctionnalité est terminée, l'une ouvre une PR et l'autre la relit et l'approuve avant de fusionner.

### Règle d'or sur les Données
- Les fichiers volumineux `.csv` dans `data/` et les bases `.duckdb` **ne doivent jamais être committés dans Git** (gérés par `.gitignore` et DVC).
- Seules les fixtures de test légères (`tests/fixtures/sample_hour.csv`) sont versionnées dans Git.

---

## 2. Vue Globale des Rôles et Répartition (Matrice RACI)

Pour équilibrer la charge de travail et valoriser les compétences de chacune :

| Composant / Tâche | Amina | Firdawss |
| :--- | :---: | :---: |
| **Environnement & `requirements.txt`** | **R** (Responsable) | **C** (Consultée) |
| **Ingestion Python & Validation Schéma** (`ingestion/`) | **R** (Responsable) | **I** (Informée) |
| **Stockage DuckDB & Ingestion Table** | **R** (Responsable) | **C** (Consultée) |
| **Tests Unitaires & Métier Python** (`pytest`, `tests/`) | **R** (Responsable) | **C** (Consultée) |
| **Orchestration Globale** (`scripts/run_pipeline.py`) | **R** (Responsable) | **C** (Consultée) |
| **Script de Rollback Sécurisé** (`scripts/rollback.py`) | **R** (Responsable) | **C** (Consultée) |
| **Configuration & Versionnement DVC** (`dvc.yaml`, `dvc add`) | **C** (Consultée) | **R** (Responsable) |
| **Configuration & Profils dbt** (`dbt_project.yml`, `profiles.yml`) | **I** (Informée) | **R** (Responsable) |
| **Modélisation dbt (Staging, Intermediate, Marts)** | **C** (Consultée) | **R** (Responsable) |
| **Tests de Qualité dbt SQL** (`dbt test`, `schema.yml`) | **C** (Consultée) | **R** (Responsable) |
| **Vérification des Versions** (`scripts/check_versions.py`) | **I** (Informée) | **R** (Responsable) |
| **CI / CD GitHub Actions** (`.github/workflows/ci.yml`) | **C** (Consultée) | **R** (Responsable) |
| **Rapport Final & Démonstration** | **Partagé (50%)** | **Partagé (50%)** |

*(R = Réalise / Responsable, C = Consultée / Relit, I = Informée)*

---

## 3. Feuille de Route Détaillée Étape par Étape (Phases 1 à 6)

```mermaid
flowchart TD
    subgraph P1 ["Phase 1 : Initialisation & DVC"]
        A1["Amina: Dépendances & Config"]
        F1["Firdawss: DVC Init & Tracking raw data"]
    end

    subgraph P2 ["Phase 2 : Ingestion & Stockage"]
        A2["Amina: Validation schéma & Ingestion DuckDB"]
        F2["Firdawss: Configuration dbt DuckDB"]
    end

    subgraph P3 ["Phase 3 : Transformations dbt & Qualité"]
        F3["Firdawss: Modèles dbt (stg, int, marts) + dbt test"]
        A3["Amina: Tests pytest + Fixtures de test"]
    end

    subgraph P4 ["Phase 4 : Orchestration & Audit"]
        A4["Amina: scripts/run_pipeline.py"]
        F4["Firdawss: scripts/check_versions.py"]
    end

    subgraph P5 ["Phase 5 : CI/CD & Rollback"]
        F5["Firdawss: GitHub Actions CI (.github/workflows/ci.yml)"]
        A5["Amina: Procédure de Rollback (scripts/rollback.py)"]
    end

    subgraph P6 ["Phase 6 : Démonstration & Rapport"]
        D1["Ensemble: Simulation de bug & Rollback"]
        D2["Ensemble: Rapport académique & Présentation"]
    end

    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> P5
    P5 --> P6
```

---

### Phase 1 : Initialisation, Dépendances et Versionnement des Données
- **Objectif :** Obtenir un environnement de dev fonctionnel et figer la version des données brutes.
- **Tâches Amina :**
  1. Compléter `requirements.txt` avec les bibliothèques requises (`pandas`, `duckdb`, `dbt-duckdb`, `pytest`, `dvc`, `python-dotenv`).
  2. Créer `.env.example` avec les chemins configurables (`DUCKDB_PATH`, `RAW_DATA_PATH`).
  3. Tester l'installation propre dans un environnement virtuel `venv`.
- **Tâches Firdawss :**
  1. Initialiser DVC dans le dépôt (`dvc init`).
  2. Configurer un storage remote DVC local (`dvc remote add -d local_remote C:\dvc_storage`).
  3. Suivre `data/raw/hour.csv` avec DVC (`dvc add data/raw/hour.csv`).
  4. Committer le pointeur `data/raw/hour.csv.dvc` et `.dvc/config` dans Git.

---

### Phase 2 : Ingestion Python, Stockage DuckDB et Setup dbt
- **Objectif :** Créer la table brute dans DuckDB et connecter dbt.
- **Tâches Amina :**
  1. Écrire `ingestion/validate_schema.py` :
     - Vérifier la présence des colonnes obligatoires (`instant`, `dteday`, `hr`, `casual`, `registered`, `cnt`).
     - Vérifier l'absence de valeurs nulles sur les clés d'identification.
     - Contrôler les types de données de base.
  2. Écrire `ingestion/load_data.py` :
     - Lire `data/raw/hour.csv` avec Pandas.
     - Valider via `validate_schema.py`.
     - Insérer les données dans `database/bike_sharing.duckdb` dans une table `raw_bike_hour`.
- **Tâches Firdawss :**
  1. Configurer `dbt_project/dbt_project.yml` (nom du projet, profil, chemins des modèles).
  2. Définir le profil local `~/.dbt/profiles.yml` pour le connecteur `duckdb`.
  3. Vérifier la bonne connexion dbt vers la base DuckDB avec `dbt debug`.

---

### Phase 3 : Modélisation dbt & Stratégie de Tests Qualité
- **Objectif :** Transformer la donnée en respectant la règle métier et valider automatiquement la qualité.
- **Tâches Firdawss :**
  1. Modèle Staging (`dbt_project/models/staging/stg_bike_hour.sql`) :
     - Cast des types (date, integer, double, boolean).
     - Renommage clair et standardisé des colonnes.
  2. Modèle Intermediate (`dbt_project/models/intermediate/int_bike_rentals.sql`) :
     - Implémenter la règle métier : `cnt = casual + registered`.
     - Isoler/filtrer les éventuelles anomalies.
  3. Modèle Marts :
     - `fct_bike_rentals.sql` : Table de faits prête pour l'analyse.
     - `mart_hourly_rentals.sql` : Agrégration par heure, météo et type de jour.
  4. Créer `dbt_project/models/schema.yml` avec les tests dbt (`unique`, `not_null`, expression test `total_rentals = casual_rentals + registered_rentals`).
- **Tâches Amina :**
  1. Créer le jeu d'échantillon `tests/fixtures/sample_hour.csv` (environ 20 lignes représentatives, incluant cas normaux et cas limites).
  2. Écrire `tests/test_ingestion.py` :
     - Tester le chargement d'un fichier valide.
     - Tester le comportement si un fichier est manquant ou corrompu.
  3. Écrire `tests/test_data_quality.py` :
     - Tester que `cnt == casual + registered`.
     - Tester qu'aucune valeur de location n'est négative.

---

### Phase 4 : Orchestration et Scripts Utilitaires
- **Objectif :** Disposer de scripts simples permettant d'exécuter et d'auditer le pipeline d'un seul coup.
- **Tâches Amina :**
  1. Écrire `scripts/run_pipeline.py` :
     - Étape 1 : Exécuter l'ingestion (`load_data.py`).
     - Étape 2 : Exécuter `dbt run`.
     - Étape 3 : Exécuter `dbt test`.
     - Étape 4 : Exécuter `pytest`.
     - Gérer proprement les codes de sortie (`exit code`) en cas d'erreur.
- **Tâches Firdawss :**
  1. Écrire `scripts/check_versions.py` :
     - Afficher la branche Git active, le dernier commit hash et le message.
     - Afficher le statut DVC et le hash du dataset suivi.
     - Afficher le statut de la base DuckDB (présence et taille du fichier).
  2. Compléter `dvc.yaml` avec les étapes de pipeline DVC (`dvc repro`).

---

### Phase 5 : Automatisation CI/CD et Procédure de Rollback
- **Objectif :** Garantir que chaque PR est testée et qu'un retour arrière est possible en cas de bug.
- **Tâches Firdawss :**
  1. Écrire `.github/workflows/ci.yml` :
     - Déclenchement sur `push` et `pull_request` (branches `main` et `develop`).
     - Installation de Python et des dépendances.
     - Exécution des tests `pytest` sur les fixtures (sans besoin de remote DVC privé).
     - Test de compilation dbt (`dbt compile`).
- **Tâches Amina :**
  1. Écrire `scripts/rollback.py` :
     - Recevoir un argument `--target-commit` (ou demander interactivement).
     - Afficher l'état actuel et ce qui va être restauré.
     - Demander une confirmation explicite (`y/N`).
     - Restaurer le code via `git checkout <commit>`.
     - Restaurer les données via `dvc checkout`.
     - Reconstruire la base DuckDB et relancer les tests.

---

### Phase 6 : Validation Finale, Scénario de Rollback & Rapport
- **Objectif commun :** Préparer la soutenance ou la remise du projet.
- **Tâches conjointes (Amina & Firdawss) :**
  1. Tester un scénario d'erreur complet :
     - Injecter volontairement une fausse donnée (`cnt != casual + registered`).
     - Observer l'échec automatique des tests dans le pipeline et la CI.
     - Exécuter `scripts/rollback.py` pour revenir à la version saine précédente.
     - Valider que tout refonctionne.
  2. Rédiger le rapport académique final (explications des choix, difficultés rencontrées, captures d'écran).

---

## 4. Fiche de Tâches : Amina

| # | Fichier / Composant | Action à réaliser | Statut |
| :-: | :--- | :--- | :-: |
| A1 | `requirements.txt` | Remplir les dépendances nécessaires | ✅ Terminé |
| A2 | `.env.example` | Définir les variables d'environnement type | ✅ Terminé |
| A3 | `ingestion/validate_schema.py` | Validation colonnes, types et règles | ✅ Terminé |
| A4 | `ingestion/load_data.py` | Lecture CSV et écriture dans DuckDB | ✅ Terminé |
| A5 | `tests/fixtures/sample_hour.csv` | Créer un mini dataset de test (20-30 lignes) | ✅ Terminé |
| A6 | `tests/test_ingestion.py` | Tests de robustesse de chargement | ✅ Terminé |
| A7 | `tests/test_data_quality.py` | Tests pytest de cohérence métier (`cnt`) | ✅ Terminé |
| A8 | `scripts/run_pipeline.py` | Script principal d'exécution séquentielle | ✅ Terminé |
| A9 | `scripts/rollback.py` | Script interactif et sécurisé de rollback | ✅ Terminé |

---

## 5. Fiche de Tâches : Firdawss

| # | Fichier / Composant | Action à réaliser | Statut |
| :-: | :--- | :--- | :-: |
| F1 | `dvc init` & config | Initialiser DVC et configurer le remote | À faire |
| F2 | `data/raw/hour.csv.dvc` | Versionner le CSV brut avec DVC | À faire |
| F3 | `dbt_project/dbt_project.yml` | Configurer le projet dbt DuckDB | À faire |
| F4 | `dbt_project/models/staging/stg_bike_hour.sql` | Standardisation et typage SQL | À faire |
| F5 | `dbt_project/models/intermediate/int_bike_rentals.sql` | Règle métier $\text{cnt} = \text{casual} + \text{registered}$ | À faire |
| F6 | `dbt_project/models/marts/fct_bike_rentals.sql` | Table de faits prête à l'emploi | À faire |
| F7 | `dbt_project/models/marts/mart_hourly_rentals.sql` | Vue analytique agrégée par heure | À faire |
| F8 | `dbt_project/models/schema.yml` | Tests de qualité dbt (`not_null`, `unique`) | À faire |
| F9 | `scripts/check_versions.py` | Affichage statut Git, DVC et DuckDB | À faire |
| F10| `.github/workflows/ci.yml` | Pipeline GitHub Actions automatisé | À faire |

---

## 6. Critères de Validation (Definition of Done)

Une tâche ou une phase est considérée comme validée si et seulement si :
1. Le code respecte les règles du projet (pas de bibliothèques superflues).
2. Aucun fichier de données lourd ou temporaire (`.csv`, `.duckdb`, `venv/`) n'est tracké dans Git.
3. Les tests correspondants s'exécutent avec succès (`pytest tests/` et `dbt test`).
4. La Pull Request a été relue, testée et approuvée par le binôme.
5. Le pipeline complet fonctionne de bout en bout via `python scripts/run_pipeline.py`.

---

## 7. Planning et Jalons Recommandés

| Semaine / Jalon | Objectifs clés | Livrables attendus |
| :--- | :--- | :--- |
| **Jalon 1 (Setup)** | Initialisation, DVC, Dépendances, Environnement | Dépôt configuré, DVC opérationnel, `hour.csv` tracké |
| **Jalon 2 (Ingestion & dbt)** | Chargement DuckDB, Staging, Intermediate, Marts | Données chargées dans DuckDB, modèles dbt compilés |
| **Jalon 3 (Qualité & Tests)** | Pytest, Tests dbt, Validation règle `cnt` | Tests au vert (pytest + dbt test) |
| **Jalon 4 (Orchestration & CI)** | `run_pipeline.py`, GitHub Actions CI | Workflow GitHub Actions réussi sur PR |
| **Jalon 5 (Rollback & Finalisation)**| `rollback.py`, Démonstration complète, Rapport | Rollback testé avec succès, rapport validé |

