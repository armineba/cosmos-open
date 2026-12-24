# Compter les pics de prix par tempête, comme les vagues

- format : 1
- identifiant : prob-4f731dc9dc
- cible A : tail risk [K1674221]
- source B : significant wave height [K1545341]
- intermédiaires : peaks over threshold [K1247836] ; generalized pareto distribution [K672149]
- publications communes : 0
- attendues au hasard : 0,18
- citations entre A et B : 14
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Les océanographes regroupent les grosses vagues par tempête et tiennent compte de leur direction. Regrouper de même les pics de prix de l'électricité par épisode météo et par régime de vent donne-t-il une mesure plus stable du risque extrême ?

## Question in English

Oceanographers group extreme waves by storm and by direction. Does grouping electricity price spikes by weather episode and wind regime give a more stable measure of tail risk?

## Pourquoi

Même loi des dépassements, mais les océanographes regroupent les dépassements par tempête et les font dépendre de la direction : ces deux étapes sont à transposer.

Hypothèse du lecteur, écrite avant tout essai : regrouper les pics de prix par épisode météo, et les faire dépendre du régime de vent, donnerait un risque de queue plus stable.

## Déjà connu

La théorie des valeurs extrêmes appliquée aux prix d'électricité existe. Le pont est connu en finance : 197 publications « value at risk » × « peaks over threshold ». L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,18 attendue au hasard (6 001 publications pour A, 9 215 pour B).
- Citations entre les deux bouts : 14.
- Variantes de mots contrôlées : risque de queue, valeur à risque × hauteur de vagues, houle extrême, surcote : 3 publications communes (ponts côtiers), pour 29 137 et 48 226 ; le pont lui-même est connu en finance (197 publications « value at risk » × « peaks over threshold »).
- Attendues au hasard pour ces variantes : 4 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 4 attendues au hasard, l'absence ne prouve que peu de chose.
- Ponts : peaks over threshold (95 publications avec A, 71 avec B) ; generalized pareto distribution (216 publications avec A, 103 avec B).

## Réserve

Ne garder que le regroupement et la direction : le reste est déjà fait.

## Comment tester

inconnu

## À lire

- W1926137788 (2004) « The Modelling of Operational Risk: Experience with the Analysis of the Data Collected by the Basel Committee »
- W2158573803 (2010) « Extreme value analysis of daily Canadian crude oil prices »
- W1984053448 (1998) « An Application of the Peaks Over Threshold Method to Predict Extremes of Significant Wave Height »
- W2090474721 (2010) « Global Estimates of Extreme Wind Speed and Wave Height »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_ef_relues.json`, rang 199 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »
