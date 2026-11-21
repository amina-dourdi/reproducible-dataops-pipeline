
## 1. Staging : standardiser les données

Ton modèle `stg_bike_hour` part de `raw_bike_hour`, le tableau chargé par Amina dans DuckDB. Il garde le même niveau de détail : **une ligne par date et heure enregistrées**. Pas de regroupement ni de suppression de lignes à cette étape.

- Renommer les colonnes : `instant` → `record_id`, `dteday` → `rental_date`, `hr` → `rental_hour`, `cnt` → `total_rentals`.
- Convertir les types : `rental_date` en `DATE`, les compteurs en entiers, et les indicateurs `holiday` et `workingday` en booléens **après validation des codes bruts**.

**Ce qu’on vérifie dans les tests :**
- **Date :** lors de l’ingestion Python, vérifier que `dteday` respecte le format attendu `YYYY-MM-DD` et représente une vraie date. Dans dbt, vérifier que `rental_date` n’est pas nulle. Une fois la valeur convertie en `DATE`, on ne peut plus vérifier la forme exacte du texte d’origine.
- **Identifiant :** tester que `record_id` est non nul et unique. Vérifier aussi que la **paire** `(rental_date, rental_hour)` est unique : deux identifiants différents pourraient désigner la même heure.
- **Codes :** vérifier que `weekday` va de `0` à `6`, que `hr` va de `0` à `23`, et que `holiday` et `workingday` valent `0` ou `1` dans les données brutes.
- **Jour de travail :** oui, c’est un test de cohérence. Si `weekday` vaut `0` (dimanche) ou `6` (samedi), **ou** si `holiday = 1`, alors `workingday` doit valoir `0`. Sinon, il doit valoir `1`. Donc **un lundi férié n’est pas un jour de travail**.

## 2. Intermediate : créer les colonnes utiles à l’analyse

Dans `int_bike_rentals`, tu peux créer `day_type` avec trois catégories : `public_holiday`, `weekend` et `working_day`. Tu définis la priorité une seule fois : **si le jour est férié, on le classe comme férié ; sinon, on distingue le week-end du jour de travail**. Cette colonne servira notamment à la question 6. Tu conserves une ligne par date et heure.

Pour **`cnt = casual + registered`**, je ne mettrais **pas** de filtre dans ce modèle. Amina vérifie la règle avant le chargement ; toi, tu ajoutes un **test SQL sur le staging** qui renvoie les lignes incohérentes. Si le test renvoie une ligne, il échoue. Si tu filtres les lignes incorrectes avant de les tester, le test risque de réussir alors que les données d’origine étaient mauvaises. Tu peux aussi tester séparément que les trois compteurs ne sont ni nuls ni négatifs.

## 3. Marts : préparer les résultats pour tes six questions

Tu n’as pas besoin de six modèles. Commence par **`fct_bike_rentals`**, une table prête à analyser qui garde **une ligne par date et heure**. Ensuite, ajoute des agrégations réutilisables si elles te servent. Voici précisément le calcul pour chaque question :

1. **Heures les plus et les moins demandées :** regrouper par `rental_hour`, calculer la moyenne de `total_rentals`, puis relever le maximum et le minimum. C’est le rôle de `mart_hourly_rentals`.
2. **Meilleur jour de la semaine :** d’abord **additionner les locations de chaque date**, puis faire la **moyenne de ces totaux** par jour de la semaine. Si tu fais directement la moyenne des lignes horaires, tu obtiens une moyenne **horaire**, pas journalière.
3. **Date et heure du record :** chercher la plus grande valeur de `total_rentals` dans `fct_bike_rentals` et afficher la date et l’heure. Pas besoin d’un mart séparé ; garde les ex æquo s’il y en a.
4. **Évolution entre 2011 et 2012 :** additionner les locations par année et mois, puis comparer janvier 2012 à janvier 2011, février à février, etc. Calculer `total_2012 - total_2011` pour chaque mois. Afficher aussi le nombre d’heures enregistrées pour contextualiser la comparaison.
5. **Heure de pointe par saison :** regrouper par saison **et** heure, calculer la moyenne des locations, puis repérer l’heure qui a la moyenne la plus élevée **dans chaque saison**.
6. **Météo à heure et type de jour identiques :** comparer, par exemple, **les jours de travail à 8 h** en météo `1` (clair ou partiellement nuageux) et en météo `3` (pluie légère ou neige légère). Pour chaque groupe `heure + type de jour`, afficher la moyenne et le nombre de relevés par catégorie. Si une catégorie manque, ne conclus pas pour ce groupe. C’est une comparaison descriptive, pas une preuve que le mauvais temps cause la baisse.

**Ton premier objectif concret :** fais fonctionner `raw_bike_hour → stg_bike_hour → fct_bike_rentals → mart_hourly_rentals` et réponds à la **question 1**. Ensuite, ajoute `day_type` dans `int_bike_rentals` quand tu abordes la **question 6**. Tu apprendras ainsi à construire et à tester une chaîne complète avant de multiplier les modèles.
