# Dictionnaire des Données, Métriques & Règles Métier (DataOps)

> **Projet :** Reproducible DataOps Pipeline with Versioning and Rollback  
> **Dataset :** UCI Bike Sharing Dataset (`hour.csv`, `day.csv`)  
> **Objectif :** Définir dès le démarrage l'ensemble des contrats de données, règles d'intégrité, métriques analytiques (KPIs) et spécifications de modélisation pour guider l'ingestion, les tests et les transformations dbt.

---

## Sommaire

1. [Vision et Objectifs Analytiques](#1-vision-et-objectifs-analytiques)
2. [Dictionnaire Exhaustif des Données Brutes](#2-dictionnaire-exhaustif-des-données-brutes)
3. [Contrats de Données & Règles de Qualité (Data Quality Gates)](#3-contrats-de-données--règles-de-qualité-data-quality-gates)
4. [Dénormalisation des Variables Physiques](#4-dénormalisation-des-variables-physiques)
5. [Catalogue des Métriques & KPIs à Calculer](#5-catalogue-des-métriques--kpis-à-calculer)
6. [Spécification des Couches de Modélisation dbt](#6-spécification-des-couches-de-modélisation-dbt)
7. [Matrice de Traçabilité des Tests (pytest vs dbt test)](#7-matrice-de-traçabilité-des-tests-pytest-vs-dbt-test)

---

## 1. Vision et Objectifs Analytiques

Le projet vise à concevoir un pipeline de données industriel et reproductible autour du partage de vélos à Washington D.C. Les données décrivent la demande horaire en vélos en fonction de facteurs temporels (heure, jour, saison) et de conditions météorologiques (température, humidité, vent, intempéries).

### Deux profils d'utilisateurs distincts :
1. **Les abonnés (`registered`) :** Utilisent principalement le vélo pour les trajets domicile-travail (pics pendulaires le matin à 8h et le soir à 17h-18h en semaine).
2. **Les occasionnels (`casual`) :** Utilisent le vélo pour les loisirs (hausse progressive les après-midis, particulièrement les week-ends et jours fériés ensoleillés).

### Enjeu DataOps :
- Garantir que **100% des lignes intégrées respectent la règle comptable fondamentale** :
  $$\text{cnt} = \text{casual} + \text{registered}$$
- Toute violation de cette règle, toute valeur manquante sur une clé temporelle ou toute anomalie de plage doit être immédiatement détectée et bloquée (*Fail-Fast*).

---

## 2. Dictionnaire Exhaustif des Données Brutes

Source : [UCI Machine Learning Repository - Bike Sharing Dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset).  
Fichier analysé : `data/raw/hour.csv` (17 379 observations, 17 colonnes).

| # | Nom colonne brute | Type source | Type DuckDB cible | Plage valide | Nullable | Description métier |
| :-: | :--- | :--- | :--- | :--- | :-: | :--- |
| 1 | `instant` | `int64` | `INTEGER` | $[1, +\infty[$ | **NON** | Identifiant séquentiel unique de la ligne |
| 2 | `dteday` | `object` (string) | `DATE` | `2011-01-01` à `2012-12-31` | **NON** | Date de l'observation (format ISO `YYYY-MM-DD`) |
| 3 | `season` | `int64` | `INTEGER` | $\{1, 2, 3, 4\}$ | **NON** | Saison : 1 = Printemps, 2 = Été, 3 = Automne, 4 = Hiver |
| 4 | `yr` | `int64` | `INTEGER` | $\{0, 1\}$ | **NON** | Année d'observation : 0 = 2011, 1 = 2012 |
| 5 | `mnth` | `int64` | `INTEGER` | $[1, 12]$ | **NON** | Mois de l'année (1 à 12) |
| 6 | `hr` | `int64` | `INTEGER` | $[0, 23]$ | **NON** | Heure de la journée (0h à 23h) |
| 7 | `holiday` | `int64` | `BOOLEAN` | $\{0, 1\}$ | **NON** | Indicateur de jour férié (1 = férié, 0 = non férié) |
| 8 | `weekday` | `int64` | `INTEGER` | $[0, 6]$ | **NON** | Jour de la semaine (0 = Dimanche, 1 = Lundi, ..., 6 = Samedi) |
| 9 | `workingday` | `int64` | `BOOLEAN` | $\{0, 1\}$ | **NON** | Jour ouvré : 1 si ni week-end ni férié, 0 sinon |
| 10 | `weathersit` | `int64` | `INTEGER` | $\{1, 2, 3, 4\}$ | **NON** | Situation météo (1: Clair, 2: Brumeux, 3: Pluie/Neige modérée, 4: Tempête) |
| 11 | `temp` | `float64` | `DOUBLE` | $[0.0, 1.0]$ | **NON** | Température normalisée en °C ($t_{\text{norm}} = t / 41$) |
| 12 | `atemp` | `float64` | `DOUBLE` | $[0.0, 1.0]$ | **NON** | Température ressentie normalisée ($at_{\text{norm}} = at / 50$) |
| 13 | `hum` | `float64` | `DOUBLE` | $[0.0, 1.0]$ | **NON** | Humidité relative normalisée ($h_{\text{norm}} = h / 100$) |
| 14 | `windspeed` | `float64` | `DOUBLE` | $[0.0, 1.0]$ | **NON** | Vitesse du vent normalisée ($w_{\text{norm}} = w / 67$) |
| 15 | `casual` | `int64` | `INTEGER` | $[0, +\infty[$ | **NON** | Nombre d'utilisateurs occasionnels non abonnés |
| 16 | `registered` | `int64` | `INTEGER` | $[0, +\infty[$ | **NON** | Nombre d'utilisateurs réguliers abonnés |
| 17 | `cnt` | `int64` | `INTEGER` | $[0, +\infty[$ | **NON** | Nombre total de vélos loués |

---

## 3. Contrats de Données & Règles de Qualité (Data Quality Gates)

Ces règles constituent les spécifications formelles vérifiées par **l'ingestion Python** et par les **tests dbt**.

### 3.1 Règle Métier Fondamentale (Tolérance Zéro)
$$\forall \text{ ligne}, \quad \text{cnt} = \text{casual} + \text{registered}$$
- Si une ligne ne respecte pas cette égalité : elle est rejetée ou marquée comme anomalie avec `is_valid_rentals_sum = FALSE`.
- Dans le pipeline analytique final, seules les lignes valides sont intégrées dans le mart.

### 3.2 Intégrité Clé & Unicité
- **Clé primaire technique :** `instant` doit être unique et strictement croissant.
- **Clé naturelle métier :** Le couple `(dteday, hr)` doit être unique (une seule observation météo/location par heure calendaire).

### 3.3 Cohérence Temporelle & Calendaire
- Si `holiday == 1`, alors `workingday == 0`.
- Si `weekday \in \{0, 6\}` (Samedi ou Dimanche), alors `workingday == 0`.
- Si `workingday == 1`, alors `weekday \in \{1, 2, 3, 4, 5\}` et `holiday == 0`.

### 3.4 Bornes des Données Physiques
- $0 \le \text{temp} \le 1.0$ (températures réelles entre $0^\circ\text{C}$ et $41^\circ\text{C}$).
- $0 \le \text{atemp} \le 1.0$ (températures ressenties réelles entre $-16^\circ\text{C}$ et $50^\circ\text{C}$).
- $0 \le \text{hum} \le 1.0$ (humidité entre $0\%$ et $100\%$).
- $0 \le \text{windspeed} \le 1.0$ (vent réel entre $0$ et $67\text{ km/h}$).
- Aucun volume de location ne peut être négatif : $\text{casual} \ge 0$, $\text{registered} \ge 0$, $\text{cnt} \ge 0$.

---

## 4. Dénormalisation des Variables Physiques

Les variables météorologiques brutes ont été normalisées par les auteurs du dataset UCI. Pour une exploitation analytique intelligible et des dashboards clairs, les modèles dbt doivent exposer à la fois la valeur normalisée et la valeur physique réelle restituée :

| Variable normalisée | Formule de dénormalisation | Unité réelle | Plage réelle observée |
| :--- | :--- | :---: | :---: |
| `temp` | $\text{temp\_celsius} = \text{temp} \times 41$ | $^\circ\text{C}$ | $[0.82^\circ\text{C}, 41.0^\circ\text{C}]$ |
| `atemp` | $\text{feeling\_temp\_celsius} = \text{atemp} \times 50$ | $^\circ\text{C}$ | $[0.0^\circ\text{C}, 50.0^\circ\text{C}]$ |
| `hum` | $\text{humidity\_percent} = \text{hum} \times 100$ | $\%$ | $[0.0\%, 100.0\%]$ |
| `windspeed` | $\text{windspeed\_kmh} = \text{windspeed} \times 67$ | $\text{km/h}$ | $[0.0, 56.99\text{ km/h}]$ |

---

## 5. Catalogue des Métriques & KPIs à Calculer

Ces métriques doivent être implémentées dans la couche **Marts** de dbt (`fct_bike_rentals.sql` et `mart_hourly_rentals.sql`) :

### 5.1 Métriques de Volume et Mix Utilisateurs (Granularité : Ligne / Heure)
- **Total Locations :** $\text{total\_rentals} = \text{cnt}$
- **Locations Occasionnelles :** $\text{casual\_rentals} = \text{casual}$
- **Locations Abonnées :** $\text{registered\_rentals} = \text{registered}$
- **Taux d'usagers occasionnels (Casual Ratio) :**
  $$\text{casual\_ratio} = \begin{cases} \frac{\text{casual}}{\text{cnt}} & \text{si } \text{cnt} > 0 \\ 0 & \text{sinon} \end{cases}$$
- **Taux d'abonnés (Registered Ratio) :**
  $$\text{registered\_ratio} = \begin{cases} \frac{\text{registered}}{\text{cnt}} & \text{si } \text{cnt} > 0 \\ 0 & \text{sinon} \end{cases}$$

### 5.2 Catégorisation des Créneaux Horaires (Périodes de la journée)
Création d'une dimension calculée `time_of_day` :
- **Nuit :** $0\text{h} \le \text{hr} \le 5\text{h}$
- **Pic du Matin (Morning Rush) :** $7\text{h} \le \text{hr} \le 9\text{h}$
- **Journée (Mid-Day) :** $10\text{h} \le \text{hr} \le 16\text{h}$
- **Pic du Soir (Evening Rush) :** $17\text{h} \le \text{hr} \le 19\text{h}$
- **Soirée :** $20\text{h} \le \text{hr} \le 23\text{h}$

### 5.3 Classification Météorologique Simplifiée
Dimension calculée `weather_category` basée sur `weathersit` :
- `1` $\rightarrow$ `'Clear / Few Clouds'` (Clair / Idéal)
- `2` $\rightarrow$ `'Mist / Cloudy'` (Couvert / Brumeux)
- `3` $\rightarrow$ `'Light Rain / Light Snow'` (Pluie légère / Dégradé)
- `4` $\rightarrow$ `'Heavy Rain / Storm'` (Conditions Extrêmes)

### 5.4 Métriques Agrégées (Pour `mart_hourly_rentals`)
Pour chaque heure de la journée ($0$ à $23$) croisée avec le type de jour (`is_workingday`) :
- **Nombre d'observations :** $\text{total\_hours\_recorded} = \text{COUNT}(*)$
- **Moyenne de locations horaires :** $\text{avg\_total\_rentals} = \text{AVG}(\text{cnt})$
- **Moyenne abonnés :** $\text{avg\_registered\_rentals} = \text{AVG}(\text{registered})$
- **Moyenne occasionnels :** $\text{avg\_casual\_rentals} = \text{AVG}(\text{casual})$
- **Plafond observé :** $\text{max\_total\_rentals} = \text{MAX}(\text{cnt})$
- **Seuil bas observé :** $\text{min\_total\_rentals} = \text{MIN}(\text{cnt})$

---

## 6. Spécification des Couches de Modélisation dbt

```mermaid
flowchart LR
    RAW["raw_bike_hour (DuckDB Table)"] --> STG["stg_bike_hour (View)"]
    STG --> INT["int_bike_rentals (View)"]
    INT --> FCT["fct_bike_rentals (Table)"]
    INT --> MART["mart_hourly_rentals (Table)"]
```

### Couche 1 : Staging (`stg_bike_hour.sql`)
- **Type de matérialisation :** `view`
- **Responsabilités :**
  - Renommer les colonnes avec des noms explicites en anglais (`instant` $\rightarrow$ `rental_id`, `hr` $\rightarrow$ `rental_hour`, `weathersit` $\rightarrow$ `weather_code`, etc.).
  - Caster rigoureusement les types : dates en `DATE`, compteurs en `INTEGER`, booléens en `BOOLEAN`, métriques en `DOUBLE`.
  - Effectuer la dénormalisation physique des températures ($^\circ\text{C}$), humidité ($\%$) et vent ($\text{km/h}$).

### Couche 2 : Intermediate (`int_bike_rentals.sql`)
- **Type de matérialisation :** `view`
- **Responsabilités :**
  - Calculer la colonne de conformité métier : `is_valid_rentals_sum = (casual + registered = cnt)`.
  - Calculer les ratios `casual_ratio` et `registered_ratio`.
  - Assigner les étiquettes métier textuelles (`season_label`, `weather_label`, `day_of_week_label`, `time_of_day_bucket`).
  - Filtrer les enregistrements corrompus pour ne propager que des données saines.

### Couche 3 : Marts (`fct_bike_rentals.sql` & `mart_hourly_rentals.sql`)
- **Type de matérialisation :** `table` (performances accrues pour les requêtes analytiques)
- **Responsabilités :**
  - `fct_bike_rentals` : Table de faits granulaire au niveau horaire avec toutes les métriques et dimensions.
  - `mart_hourly_rentals` : Table dimensionnelle agrégée par heure ($0..23$) et jour ouvré ($0/1$) pour faciliter la création de visualisations et l'analyse de patterns.

---

## 7. Matrice de Traçabilité des Tests (pytest vs dbt test)

| Règle / Contrôle | Outil | Fichier de Test | Type de Test |
| :--- | :---: | :--- | :--- |
| Présence des colonnes obligatoires | **pytest** | `tests/test_ingestion.py` | Unitaire Python |
| Validation des types Pandas | **pytest** | `tests/test_ingestion.py` | Unitaire Python |
| Absence de valeurs nulles critiques | **pytest** | `tests/test_ingestion.py` | Intégration Python |
| Règle $\text{cnt} = \text{casual} + \text{registered}$ | **pytest** | `tests/test_data_quality.py` | Assertion unitaire |
| Plages de valeurs positives ($\ge 0$) | **pytest** | `tests/test_data_quality.py` | Assertion unitaire |
| Unicité de `rental_id` | **dbt** | `dbt_project/models/schema.yml` | `unique` test dbt |
| Non-nullité de toutes les colonnes clés | **dbt** | `dbt_project/models/schema.yml` | `not_null` test dbt |
| Valeurs acceptées saison (`1, 2, 3, 4`) | **dbt** | `dbt_project/models/schema.yml` | `accepted_values` |
| Règle métier en SQL (`cnt = casual + registered`) | **dbt** | `dbt_project/models/schema.yml` | Expression test / singular SQL test |
