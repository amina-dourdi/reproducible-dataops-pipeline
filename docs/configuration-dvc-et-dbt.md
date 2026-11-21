# Configuration initiale de DVC et dbt

Ce guide couvre deux tâches : **versionner `hour.csv` avec DVC**, puis **connecter dbt à DuckDB**. Il ne crée aucun modèle SQL, test de données ou script d’ingestion. Exécuter les commandes depuis la racine du dépôt, dans PowerShell.

## 1. Préparer l’environnement Python

Si `.venv` existe déjà, réutiliser cet environnement. Sinon :

```powershell
python -m venv .venv
```

Si les dépendances sont déjà renseignées dans `requirements.txt`, les installer avec `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Sinon, installer les outils nécessaires à cette configuration :

```powershell
.\.venv\Scripts\python.exe -m pip install dvc dbt-duckdb
.\.venv\Scripts\dbt.exe --version
.\.venv\Scripts\python.exe -m pip install dvc
.\.venv\Scripts\dvc.exe --version
```

`dbt-duckdb` est l’adaptateur qui permet à dbt d’utiliser DuckDB. Les chemins vers les exécutables évitent d’avoir à activer l’environnement dans PowerShell.

dbt : version: 1.12.7
dvc : version: 3.67.1


## 2. DVC — Initialiser et suivre le CSV (Firdawss)

```powershell
git status --short --branch
Test-Path .\data\raw\hour.csv
Test-Path .\.dvc
```

Travailler sur une branche dédiée, pas directement sur `main`. Le premier `Test-Path` doit afficher `True` : sinon, récupérer le CSV avant de continuer. Si le deuxième affiche `False`, initialiser DVC une seule fois pour le dépôt :

```powershell
.\.venv\Scripts\dvc.exe init
```

Si `hour.csv` n’est pas encore suivi et que `data/raw/hour.csv.dvc` n’existe pas :

```powershell
.\.venv\Scripts\dvc.exe add data/raw/hour.csv
.\.venv\Scripts\dvc.exe status
git status --short
```

`dvc add` place une copie du CSV dans le cache DVC local et crée `data/raw/hour.csv.dvc`, le fichier de suivi à mettre dans Git. Le CSV reste présent dans `data/raw/`. Si `dvc add` indique que le CSV est déjà suivi par Git, s’arrêter et vérifier l’état du dépôt avant de modifier l’index.

### À quoi sert `dvc.yaml` ?

`hour.csv.dvc` suit **un fichier de données**. `dvc.yaml` décrit **les étapes reproductibles d’un pipeline**. Il n’est pas nécessaire pour `dvc add`, `dvc push` ou `dvc pull`. À ce stade, laisser le fichier existant vide ou y mettre explicitement :

```yaml
stages: {}
```

Ne pas encore définir d’étapes ni lancer `dvc repro`. Les commandes d’ingestion et de transformation seront ajoutées plus tard, une fois définies.

## 3. DVC — Partager les données avec Amina

Le **remote DVC** stocke le CSV ; GitHub stocke le fichier de suivi et la configuration du dépôt. Choisir un stockage accessible aux deux machines. Un dossier sur le disque de Firdawss seul ne suffit pas.

Par exemple, **si vous avez déjà un dossier réseau partagé**, remplacer le chemin d’exemple ci-dessous par son chemin réel, accessible aux deux :

```powershell
.\.venv\Scripts\dvc.exe remote add -d shared '\\serveur\partage\dvc-bike-sharing'
.\.venv\Scripts\dvc.exe remote list
.\.venv\Scripts\dvc.exe push data/raw/hour.csv.dvc
```

`-d` définit le remote par défaut. Pour un stockage cloud, utiliser l’URL et le module DVC adaptés au fournisseur. Ne jamais mettre de jetons ou de mots de passe dans la configuration versionnée. Si aucun stockage partagé n’a encore été choisi, s’arrêter après `dvc add` : le suivi local est prêt, mais Amina ne pourra pas encore télécharger le CSV.

Après un `dvc push` réussi, partager via la branche de travail et une PR : les fichiers d’initialisation DVC (notamment `.dvc/config`), `data/raw/hour.csv.dvc` et les éventuelles modifications de fichiers `.gitignore` générées par DVC. Vérifier avec `git status --short` et `git diff --cached --stat` que ni le CSV, ni le cache, ni `.venv`, ni une base DuckDB ne sont dans le commit.

..
## 4. dbt — Définir le projet commun

Dans `dbt_project/dbt_project.yml`, mettre :

```yaml
name: bike_sharing
version: '1.0.0'
config-version: 2
profile: bike_sharing_project
```

Ce fichier est partagé via Git. Il définit l’identité du projet et le nom du profil de connexion. On n’ajoute pas encore les paramètres des couches de modèles.

## 5. dbt — Créer le profil de connexion local

Le fichier dbt_project/profiles.yml est versionné dans Git. Amina le récupère avec le projet et ne le recrée pas. Chaque membre définit DBT_DUCKDB_PATH dans sa session PowerShell pour pointer vers la base DuckDB utilisée sur sa machine.


```powershell
code .\dbt_project\profiles.yml
```

Dans `profiles.yml` (au pluriel), ajouter le bloc ci-dessous. Si le fichier existe déjà, préserver les autres profils et ne pas dupliquer la clé `bike_sharing_project`.

```yaml
bike_sharing_project:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "{{ env_var('DBT_DUCKDB_PATH') }}"
      schema: main
```

Le nom du profil correspond à celui de `dbt_project.yml`. La cible `dev` indique quelle connexion utiliser. `schema: main` désigne le schéma DuckDB, pas la branche Git. La variable `DBT_DUCKDB_PATH` permet à chacune d’utiliser son propre chemin sans modifier le projet partagé.

## 6. Vérifier uniquement la connexion dbt

Depuis la racine du dépôt :

```powershell
$env:DBT_DUCKDB_PATH = Join-Path (Get-Location).Path "database\bike_sharing_dbt_dev.duckdb"

.\.venv\Scripts\dbt.exe debug --project-dir .\dbt_project --profiles-dir .\dbt_project
```

`dbt debug` vérifie que dbt trouve sa configuration et se connecte à DuckDB. Il peut créer une base locale vide : c’est normal. **Aucune table brute, aucun modèle et aucun test de données ne sont nécessaires pour cette vérification.** La variable doit être redéfinie dans un nouveau terminal. Plus tard, elle devra pointer vers la base utilisée par l’ingestion d’Amina.

La configuration initiale est terminée quand `hour.csv.dvc` est créé, que le partage DVC a été vérifié sur les deux machines si le remote est disponible, et que `dbt debug` réussit.

Sources : [Commandes DVC](https://doc.dvc.org/command-reference/add), [Structure de `dvc.yaml`](https://doc.dvc.org/user-guide/project-structure/dvcyaml-files), [Adaptateur dbt-duckdb](https://github.com/duckdb/dbt-duckdb).
