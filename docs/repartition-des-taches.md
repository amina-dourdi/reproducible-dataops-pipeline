# Répartition des tâches — Amina et Firdawss

**Projet :** Reproducible DataOps Pipeline with Versioning and Rollback

## Amina — Ingestion, validation et orchestration

- **Environnement :** préparer `requirements.txt` et `.env.example`, puis vérifier l’installation dans un environnement virtuel.
- **Ingestion et stockage :** lire `hour.csv`, vérifier les colonnes, les types et les valeurs obligatoires. Rejeter les données si `cnt` diffère de `casual + registered`, avant toute écriture dans la table DuckDB `raw_bike_hour`.
- **Tests Python :** préparer un échantillon valide et un échantillon invalide. Avec `pytest`, vérifier que le premier est chargé et que le second est rejeté sans modifier la table brute.
- **Orchestration :** écrire `scripts/run_pipeline.py` pour enchaîner l’ingestion, la construction et les tests dbt, puis les tests Python. Arrêter le pipeline dès qu’une étape échoue.

## Firdawss — Exploration, transformations et automatisation

- **Exploration :** terminer le notebook sur `hour.csv`, documenter les observations et prototyper les transformations pour les questions d’analyse retenues.
- **Versionnement DVC :** initialiser DVC, suivre `hour.csv` et configurer un stockage partagé accessible aux deux membres. Versionner les métadonnées DVC dans Git, pas le CSV brut. Coordonner avec Amina la définition des étapes dans `dvc.yaml`.
- **Modélisation dbt :** configurer la connexion à DuckDB et développer les modèles de staging, intermédiaires et analytiques. Construire une table de faits par date et heure, puis commencer les agrégations par les locations moyennes selon l’heure de la journée.
- **Tests dbt :** vérifier l’unicité des clés et l’absence de valeurs nulles dans les colonnes obligatoires. Tester la cohérence des totaux dans le modèle de staging, avant tout filtrage.
- **Audit et CI :** écrire `scripts/check_versions.py` pour identifier le commit Git et la version DVC et vérifier la présence de la base DuckDB. Configurer GitHub Actions pour exécuter `pytest`, charger l’échantillon valide dans une base temporaire et exécuter `dbt build`, sans dépendre du stockage DVC partagé.

## Responsabilités communes

- **Intégration :** convenir dès le départ du chemin de la base, du schéma de `raw_bike_hour` et des échantillons de test. Amina produit la table brute ; Firdawss l’utilise comme source dbt.
- **Rollback :** Firdawss implémente la récupération et la vérification des données DVC correspondant au commit stable. Amina implémente la reconstruction de DuckDB et la relance des tests. Les deux intègrent ces étapes dans `scripts/rollback.py` et les testent dans un espace isolé pour préserver le travail en cours.
- **Validation et rendu :** relire les pull requests l’une de l’autre. Démontrer ensemble qu’une version saine passe, qu’un total incohérent bloque le pipeline et que le rollback rétablit les résultats attendus. Rédiger le rapport et préparer la présentation ensemble.
