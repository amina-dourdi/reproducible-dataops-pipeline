# Reproducible DataOps Pipeline with Versioning and Rollback

> **Projet Académique Data Engineering & DataOps**  
> Pipeline de données reproductible intégrant le versionnement du code (Git), le versionnement des données (DVC), le stockage analytique (DuckDB), les transformations modulaires (dbt), la validation automatisée (pytest & dbt tests), et une procédure sécurisée de rollback.  
> 👥 **Organisation de l'équipe (Amina & Firdawss) :** Voir la répartition détaillée des tâches dans [docs/tasks_division.md](docs/tasks_division.md).  
> 📊 **Dictionnaire des données & Métriques :** Voir le contrat de données complet dans [docs/metrics_and_data_dictionary.md](docs/metrics_and_data_dictionary.md).  
> 📓 **Notebook d'Exploration (EDA) :** Voir l'analyse détaillée dans [notebooks/01_exploratory_data_analysis.ipynb](notebooks/01_exploratory_data_analysis.ipynb).

---

## Sommaire

1. [Contexte et Objectifs](#1-contexte-et-objectifs)
2. [Dataset & Règle Métier](#2-dataset--règle-métier)
3. [Stack Technologique](#3-stack-technologique)
4. [Architecture Globale du Pipeline](#4-architecture-globale-du-pipeline)
5. [Arborescence et Rôle des Composants](#5-arborescence-et-rôle-des-composants)
6. [Guide d'Installation Pas à Pas](#6-guide-dinstallation-pas-à-pas)
7. [Configuration de DuckDB et dbt](#7-configuration-de-duckdb-et-dbt)
8. [Versionnement des Données avec DVC](#8-versionnement-des-données-avec-dvc)
9. [Exécution du Pipeline](#9-exécution-du-pipeline)
10. [Tests et Contrôle Qualité](#10-tests-et-contrôle-qualité)
11. [Procédure de Rollback](#11-procédure-de-rollback)
12. [Intégration Continue (CI / GitHub Actions)](#12-intégration-continue-ci--github-actions)
13. [Recommandations d'Implémentation pour les Fichiers](#13-recommandations-dimplémentation-pour-les-fichiers)

---

## 1. Contexte et Objectifs

Dans un cycle DataOps moderne, la reproductibilité et la traçabilité sont primordiales :
- Un pipeline ne doit pas dépendre de modifications ad hoc manuelles.
- Chaque version du code doit être associée de manière univoque à une version des données.
- Toute anomalie de qualité doit bloquer la chaîne de traitement (principe du *Fail-Fast*).
- En cas de régression ou de corruption, une procédure de retour arrière (**Rollback**) doit pouvoir ramener le système dans un état stable et vérifié.

### Objectifs du projet :
- **Collecter et ingérer** des données brutes de manière reproductible.
- **Valider le schéma et la conformité** des données dès l'entrée (Data Contract / Ingestion Validation).
- **Stocker localement** les données dans un moteur analytique moderne et rapide (**DuckDB**).
- **Transformer et modéliser** les données selon l'architecture en couches avec **dbt** (Staging $\rightarrow$ Intermediate $\rightarrow$ Marts).
- **Contrôler la qualité** par des tests unitaires et d'intégration (**pytest**, **dbt test**).
- **Versionner conjointement** le code source via **Git** et les données via **DVC**.
- **Automatiser** les tests via **GitHub Actions**.
- **Garantir le rollback** cohérent code + données sans perte d'intégrité.

---

## 2. Dataset & Règle Métier

Le projet s'appuie sur le jeu de données public **UCI Bike Sharing Dataset** :
- **Source officielle :** [UCI Machine Learning Repository - Bike Sharing Dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)
- **Fichier principal :** `hour.csv` (relevé horaire du nombre de vélos en libre-service partagés à Washington D.C., avec météo et calendrier).
- **Fichier facultatif :** `day.csv` (agrégation journalière).

### Règle métier critique
La colonne totale `cnt` (count) doit strictement vérifier :
$$\text{cnt} = \text{casual} + \text{registered}$$

- `casual` : nombre de locations par des utilisateurs occasionnels.
- `registered` : nombre de locations par des utilisateurs abonnés.
- `cnt` : total des locations pour l'heure donnée.

Toute ligne où $\text{cnt} \neq \text{casual} + \text{registered}$ est considérée comme une anomalie de données à intercepter impérativement avant l'intégration dans les tables analytiques.

---

## 3. Stack Technologique

Le projet respecte un périmètre technologique strict et maîtrisé, sans surcouche inutile (pas d'Airflow, Kafka, Streamlit ou modèles ML complexes) :

| Rôle | Outil | Description & Usage |
| :--- | :--- | :--- |
| **Langage de base** | Python 3.10+ | Orchestration locale, ingestion et validation de données |
| **Manipulation de données** | Pandas | Lecture des CSV bruts, validation des types et valeurs manquantes |
| **Entrepôt analytique (DWH)** | DuckDB | Moteur SQL OLAP embarqué performant (fichier `.duckdb`) |
| **Transformations SQL** | dbt Core + dbt-duckdb | Modélisation en couches, lignage, documentation et tests SQL |
| **Tests Python** | pytest | Tests unitaires sur l'ingestion, le schéma et les fixtures |
| **Tests de données SQL** | dbt tests | Vérifications d'intégrité (`not_null`, `unique`, règles métier SQL) |
| **Versionnement de code** | Git / GitHub | Suivi des versions des scripts, modèles dbt et workflows CI |
| **Versionnement des données** | DVC (Data Version Control) | Suivi des pointeurs de datasets volumineux (`.dvc`, `dvc.lock`) |
| **CI / CD** | GitHub Actions | Exécution automatique des tests à chaque push et Pull Request |

---

## 4. Architecture Globale du Pipeline

Le diagramme ci-dessous illustre le cycle complet, de la donnée brute jusqu'aux tables finales prêtes pour l'analyse :

```mermaid
flowchart TD
    subgraph Data_Sources ["1. Source de Données"]
        UCI["UCI Bike Sharing (hour.csv)"]
    end

    subgraph Versioning ["2. Versionnement Hybride"]
        DVC["DVC (data/raw/hour.csv.dvc)"]
        GIT["Git (Code, dbt, tests, scripts)"]
    end

    subgraph Ingestion_Validation ["3. Ingestion & Validation Python"]
        LOAD["ingestion/load_data.py"]
        VAL["ingestion/validate_schema.py"]
        PYTEST["tests/test_ingestion.py"]
    end

    subgraph Storage ["4. Stockage Analytique"]
        DUCK["database/bike_sharing.duckdb"]
    end

    subgraph DBT_Transformations ["5. Transformations dbt (dbt-duckdb)"]
        STG["staging: stg_bike_hour"]
        INT["intermediate: int_bike_rentals"]
        MARTS["marts: fct_bike_rentals & mart_hourly_rentals"]
        DBT_TEST["dbt test (Qualité & Métier)"]
    end

    subgraph CI_CD ["6. Automatisation & Résilience"]
        GHA["GitHub Actions (ci.yml)"]
        RB["scripts/rollback.py"]
    end

    UCI --> LOAD
    LOAD --> VAL
    VAL --> PYTEST
    VAL -->|Données conformes| DUCK
    DUCK --> STG
    STG --> INT
    INT --> MARTS
    MARTS --> DBT_TEST
    DBT_TEST --> GHA

    UCI -.-> DVC
    GIT -.-> GHA
    RB -.->|En cas d'échec| DVC
    RB -.->|En cas d'échec| GIT
```

---

## 5. Arborescence et Rôle des Composants

L'ensemble de la structure du projet a été généré avec des fichiers prêts à être complétés :

```text
reproducible-dataops-pipeline/
│
├── data/
│   ├── raw/                  # Données brutes sources (ex: hour.csv), gérées par DVC
│   ├── cleaned/              # Données nettoyées intermédiaires éventuelles
│   └── processed/            # Données finales exportées au besoin
│
├── ingestion/
│   ├── __init__.py           # Package Python pour l'ingestion
│   ├── load_data.py          # Chargement du CSV, parsing et connexion DuckDB
│   └── validate_schema.py    # Validation des colonnes, types et valeurs nulles
│
├── dbt_project/
│   ├── dbt_project.yml       # Configuration du projet dbt (connexion duckdb, profils)
│   └── models/
│       ├── staging/
│       │   └── stg_bike_hour.sql        # Standardisation des colonnes et casting SQL
│       ├── intermediate/
│       │   └── int_bike_rentals.sql     # Règle métier cnt = casual + registered, enrichissement
│       └── marts/
│           ├── fct_bike_rentals.sql     # Table de faits principale
│           └── mart_hourly_rentals.sql  # Vue analytique agrégée pour les dashboards
│
├── tests/
│   ├── fixtures/             # Jeux de données d'échantillon pour tests unitaires déconnectés
│   ├── test_ingestion.py     # Tests pytest sur l'ingestion et la robustesse des lectures
│   └── test_data_quality.py  # Tests pytest sur la règle cnt et la cohérence temporelle
│
├── scripts/
│   ├── run_pipeline.py       # Orchestrateur local exécutant le pipeline de bout en bout
│   ├── rollback.py           # Script interactif sécurisé de restauration code + données
│   └── check_versions.py     # Affichage et audit des versions Git et DVC actives
│
├── database/                 # Répertoire d'accueil du fichier DuckDB (exclu de Git)
│
├── .github/
│   └── workflows/
│       └── ci.yml            # Pipeline CI GitHub Actions (validation à chaque PR)
│
├── dvc.yaml                  # Définition des étapes et dépendances du pipeline DVC
├── requirements.txt          # Liste des dépendances Python requises
├── .gitignore                # Fichiers et dossiers à exclure de Git (.duckdb, venv, caches)
├── .dvcignore                # Fichiers à exclure de DVC
├── .env.example              # Gabarit des variables d'environnement (chemins, configs)
└── README.md                 # Documentation complète d'architecture et d'utilisation
```

---

## 6. Guide d'Installation Pas à Pas

### Étape 1 : Cloner le dépôt et naviguer dans le dossier

```bash
git clone <URL_DU_DEPOT>
cd reproducible-dataops-pipeline
```

### Étape 2 : Créer et activer un environnement virtuel Python

Sous Linux / macOS :
```bash
python3 -m venv venv
source venv/bin/activate
```

Sous Windows (PowerShell) :
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### Étape 3 : Installer les dépendances

Assurez-vous que le fichier `requirements.txt` contient les bibliothèques requises (voir [Section 13](#13-recommandations-dimplémentation-pour-les-fichiers)), puis exécutez :

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 7. Configuration de DuckDB et dbt

`dbt` utilise un fichier de profil externe situé hors du dépôt Git pour éviter d'exposer des chemins absolus ou des identifiants :
- Sous Linux / macOS : `~/.dbt/profiles.yml`
- Sous Windows : `%USERPROFILE%\.dbt\profiles.yml` (par exemple `C:\Users\<user>\.dbt\profiles.yml`)

### Configuration recommandée du profil dbt DuckDB

Créez ou modifiez le fichier `~/.dbt/profiles.yml` avec la configuration suivante :

```yaml
bike_sharing_project:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: database/bike_sharing.duckdb
      schema: main
      threads: 4
```

> [!NOTE]
> Le nom du profil dans `profiles.yml` (`bike_sharing_project`) doit correspondre exactement au champ `profile:` déclaré dans `dbt_project/dbt_project.yml`.

### Vérification de la connexion dbt

Depuis le dossier `dbt_project/` :
```bash
cd dbt_project
dbt debug
cd ..
```
Si la configuration est correcte, tous les contrôles doivent afficher `OK`.

---

## 8. Versionnement des Données avec DVC

DVC assure le suivi des fichiers volumineux (comme `hour.csv`) en ne conservant dans Git que de petits fichiers pointeurs textuels (ex. `data/raw/hour.csv.dvc`).

### Cycle de vie DVC type :

1. **Initialiser DVC dans le projet :**
   ```bash
   dvc init
   git commit -m "Initialize DVC"
   ```

2. **Ajouter le dataset brut à DVC :**
   Téléchargez `hour.csv` dans `data/raw/`, puis :
   ```bash
   dvc add data/raw/hour.csv
   ```
   DVC crée le fichier `data/raw/hour.csv.dvc` et ajoute `data/raw/hour.csv` au `.gitignore`.

3. **Versionner le pointeur dans Git :**
   ```bash
   git add data/raw/hour.csv.dvc .gitignore
   git commit -m "feat(data): track hour.csv with DVC"
   ```

4. **Configurer un remote DVC local (pour développement/académique) :**
   ```bash
   dvc remote add -d mylocalremote /tmp/dvc_storage   # Sous Linux/macOS
   # ou sous Windows :
   dvc remote add -d mylocalremote C:\dvc_storage
   git add .dvc/config
   git commit -m "chore(dvc): configure local remote"
   ```

5. **Pousser les données sur le remote :**
   ```bash
   dvc push
   ```

6. **Récupérer les données associées à un commit Git :**
   ```bash
   dvc pull
   # ou dvc checkout
   ```

---

## 9. Exécution du Pipeline

Le pipeline peut être lancé soit de manière unifiée via le script d'orchestration, soit étape par étape.

### Option A : Exécution globale avec `run_pipeline.py`

Le script `scripts/run_pipeline.py` exécute la séquence complète avec gestion d'erreurs :

```bash
python scripts/run_pipeline.py
```

### Option B : Exécution pas à pas

1. **Ingestion et validation Python dans DuckDB :**
   ```bash
   python ingestion/load_data.py
   ```
2. **Exécution des modèles dbt :**
   ```bash
   cd dbt_project
   dbt run
   ```
3. **Exécution des tests dbt :**
   ```bash
   dbt test
   cd ..
   ```
4. **Exécution des tests de qualité Python :**
   ```bash
   pytest tests/ -v
   ```
5. **Vérification des versions actives :**
   ```bash
   python scripts/check_versions.py
   ```

---

## 10. Tests et Contrôle Qualité

La qualité des données est garantie à deux niveaux complémentaires :

### 1. Tests Python (`pytest`)
- Situés dans le dossier `tests/`.
- Testent les fonctions d'ingestion avec un échantillon léger de données (`tests/fixtures/sample_hour.csv`).
- Vérifient la présence des colonnes indispensables (`dteday`, `hr`, `casual`, `registered`, `cnt`).
- Contrôlent l'absence de valeurs aberrantes (ex: `cnt < 0`) et la validité de l'égalité $\text{cnt} = \text{casual} + \text{registered}$.
- Pour exécuter :
  ```bash
  pytest tests/
  ```

### 2. Tests SQL dbt (`dbt test`)
- Définis dans des fichiers YAML au sein de `dbt_project/models/`.
- Tests génériques : `not_null` et `unique` sur les clés primaires (ex: `instant`, combinaison date + heure).
- Tests d'expression ou singuliers : validation de la règle $\text{cnt} = \text{casual} + \text{registered}$ directement en SQL.
- Pour exécuter :
  ```bash
  cd dbt_project && dbt test && cd ..
  ```

---

## 11. Procédure de Rollback

Le rollback permet de restaurer une version fonctionnelle antérieure en synchronisant le code et les données.

> [!WARNING]
> Un rollback ne doit jamais être exécuté sans validation humaine explicite. Le script demande une confirmation préalable en affichant les identifiants de commit et le hash DVC visé.

### Déroulement logique du Rollback :

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Développeur / Opérateur
    participant Script as scripts/rollback.py
    participant Git as Git (Code Source)
    participant DVC as DVC (Cache & Données)
    participant DuckDB as database/bike_sharing.duckdb
    participant Tests as pytest & dbt test

    Admin->>Script: python scripts/rollback.py --target-commit <COMMIT_HASH>
    Script->>Admin: Affichage du diff, état courant et demande de confirmation [y/N]
    Admin->>Script: Confirmation explicite ('y')
    Script->>Git: git checkout <COMMIT_HASH>
    Script->>DVC: dvc checkout
    Script->>DuckDB: Suppression et reconstruction des tables
    Script->>Tests: Rejeu de la suite de tests
    Tests-->>Script: Validation (Succès)
    Script-->>Admin: Système restauré avec succès à l'état stable
```

### Commandes manuelles équivalentes (en cas de besoin) :

```bash
# 1. Identifier le commit stable précédent
git log --oneline -n 5

# 2. Restaurer le commit Git
git checkout <STABLE_COMMIT_HASH>

# 3. Restaurer les données associées via DVC
dvc checkout

# 4. Reconstruire la base DuckDB et relancer les transformations
python ingestion/load_data.py
cd dbt_project && dbt run && dbt test && cd ..

# 5. Valider avec les tests unitaires
pytest tests/
```

---

## 12. Intégration Continue (CI / GitHub Actions)

Le fichier `.github/workflows/ci.yml` automatise la validation sur chaque branche et Pull Request :
- Initialise un environnement Python.
- Installe les dépendances via `requirements.txt`.
- Utilise le dataset de test autonome dans `tests/fixtures/` pour ne pas dépendre d'un remote DVC distant privé.
- Exécute l'ingestion de test dans une base DuckDB éphémère.
- Lance les tests `pytest` et les tests `dbt`.
- Toute régression bloque la fusion de la Pull Request.

---

## 13. Recommandations d'Implémentation pour les Fichiers

Afin d'aider les étudiants à compléter les fichiers actuellement vides, voici les spécifications recommandées pour chaque composant clé :

### A. `requirements.txt`
```text
pandas>=2.0.0
duckdb>=0.9.0
dbt-core>=1.7.0
dbt-duckdb>=1.7.0
dvc>=3.30.0
pytest>=7.4.0
python-dotenv>=1.0.0
```

### B. `.gitignore`
```gitignore
# Python & Environnements
__pycache__/
*.py[cod]
*$py.class
venv/
.env

# Données & Entrepôt (Ne JAMAIS committer la base brute ni DuckDB)
database/*.duckdb
database/*.duckdb.wal
data/raw/*.csv
data/cleaned/*.csv
data/processed/*.csv

# Exception pour les fixtures de tests
!tests/fixtures/*.csv
!.gitkeep

# dbt
dbt_project/target/
dbt_project/dbt_packages/
dbt_project/logs/

# DVC local storage
.dvc/cache/
.dvc/tmp/
```

### C. `.env.example`
```bash
# Variables d'environnement pour le pipeline
DUCKDB_PATH=database/bike_sharing.duckdb
RAW_DATA_PATH=data/raw/hour.csv
FIXTURE_DATA_PATH=tests/fixtures/sample_hour.csv
DBT_PROFILES_DIR=./dbt_project
```

### D. `dbt_project/dbt_project.yml`
```yaml
name: 'bike_sharing'
version: '1.0.0'
config-version: 2

profile: 'bike_sharing_project'

model-paths: ["models"]
test-paths: ["tests"]
target-path: "target"
clean-targets:
  - "target"
  - "dbt_packages"

models:
  bike_sharing:
    staging:
      +materialized: view
    intermediate:
      +materialized: view
    marts:
      +materialized: table
```

### E. `dbt_project/models/staging/stg_bike_hour.sql`
```sql
-- Standardisation des types et renommage explicite
select
    cast(instant as integer) as rental_id,
    cast(dteday as date) as rental_date,
    cast(season as integer) as season_code,
    cast(yr as integer) as year_code,
    cast(mnth as integer) as month_code,
    cast(hr as integer) as rental_hour,
    cast(holiday as boolean) as is_holiday,
    cast(weekday as integer) as day_of_week,
    cast(workingday as boolean) as is_workingday,
    cast(weathersit as integer) as weather_condition_code,
    cast(temp as double) as normalized_temperature,
    cast(atemp as double) as normalized_feeling_temperature,
    cast(hum as double) as humidity,
    cast(windspeed as double) as wind_speed,
    cast(casual as integer) as casual_rentals,
    cast(registered as integer) as registered_rentals,
    cast(cnt as integer) as total_rentals
from raw_bike_hour
```

### F. `dbt_project/models/intermediate/int_bike_rentals.sql`
```sql
-- Application de la règle métier et filtrage des anomalies
with source as (
    select * from {{ ref('stg_bike_hour') }}
)
select
    *,
    (casual_rentals + registered_rentals) as calculated_total_rentals,
    case
        when total_rentals = (casual_rentals + registered_rentals) then true
        else false
    end as is_valid_rentals_sum
from source
where total_rentals = (casual_rentals + registered_rentals)
```

### G. `dbt_project/models/marts/fct_bike_rentals.sql`
```sql
-- Table de faits finale pour le reporting analytique
select
    rental_id,
    rental_date,
    rental_hour,
    is_holiday,
    is_workingday,
    weather_condition_code,
    normalized_temperature,
    humidity,
    wind_speed,
    casual_rentals,
    registered_rentals,
    total_rentals
from {{ ref('int_bike_rentals') }}
```

### H. `.github/workflows/ci.yml`
```yaml
name: DataOps CI Pipeline

on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main ]

jobs:
  test-and-validate:
    runs-on: ubuntu-latest

    steps:
      - name: Checkout code
        uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run Pytest on Fixtures
        run: |
          pytest tests/ -v

      - name: Setup Dummy dbt Profile
        run: |
          mkdir -p ~/.dbt
          echo "bike_sharing_project:
            target: ci
            outputs:
              ci:
                type: duckdb
                path: database/ci_bike_sharing.duckdb
                schema: main" > ~/.dbt/profiles.yml

      - name: Test dbt Compilation
        run: |
          cd dbt_project
          dbt compile --target ci
```

---

## 14. Auteurs et Licence

- **Projet :** DataOps Pipeline Reproductible avec Versionnement et Rollback
- **Cadre :** Formation Ingénieur Data / Cloud Computing
- **Licence :** MIT Academic License
