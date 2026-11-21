# Guide d’Amina — Exécuter le pipeline DataOps

Depuis PowerShell, place-toi à la racine du projet après avoir récupéré la branche qui contient le fichier `dbt_project/profiles.yml`. Tu réutilises ce profil : inutile de le recréer dans ton dossier utilisateur.

## 1. Préparer l’environnement

Si l’environnement virtuel n’existe pas encore :

```powershell
python -m venv .venv
```

Installe les dépendances du projet dès que `requirements.txt` est renseigné :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Si tu veux seulement vérifier la connexion et que dbt n’est pas encore installé, utilise `..venvScriptspython.exe -m pip install dbt-duckdb`. Pas besoin d’activer l’environnement : les commandes appellent directement ses exécutables.

## 2. Indiquer la base DuckDB et vérifier la connexion

```powershell
$env:DBT_DUCKDB_PATH = Join-Path (Get-Location).Path "database\bike_sharing_dbt_dev.duckdb"
.\.venv\Scripts\dbt.exe debug --project-dir .\dbt_project --profiles-dir .\dbt_project
```

Le chemin est celui de la base d’exercice de Firdawss. Pour l’intégration, remplace-le par **le fichier DuckDB que ton script d’ingestion utilise**. Redéfinis la variable si tu ouvres un nouveau terminal.

`All checks passed!` confirme la connexion, pas la présence des données ni de `main.raw_bike_hour`. Aucun CSV n’est nécessaire pour ce contrôle.

## 3. Préparer le CSV avant l’exécution complète

Vérifie que `data/raw/hour.csv` est présent. Si le stockage DVC partagé est configuré, que tu y as accès et que Firdawss a envoyé les données, récupère la version suivie :

```powershell
.\.venv\Scripts\dvc.exe pull data/raw/hour.csv.dvc
```

Tu n’as pas à refaire `dvc init` ni `dvc add`. Tant que le stockage partagé n’est pas prêt, il te faut une copie locale du CSV pour exécuter l’ingestion.

## 4. Exécuter le pipeline lorsque les deux parties sont prêtes

Quand `scripts/run_pipeline.py` est implémenté et que les modèles dbt sont disponibles, lance depuis le même terminal :

```powershell
.\.venv\Scripts\python.exe .\scripts\run_pipeline.py
```

L’ingestion doit créer `main.raw_bike_hour` dans la même base que celle lue par dbt. Si le script principal n’est pas encore prêt mais que l’ingestion et les modèles le sont, lance d’abord ton ingestion, puis :

```powershell
.\.venv\Scripts\dbt.exe build --project-dir .\dbt_project --profiles-dir .\dbt_project
```

Contrairement à `dbt debug`, `dbt build` construit les modèles et exécute leurs tests : c’est ce qui permet de vérifier que le chargement Python et les transformations dbt fonctionnent ensemble.
