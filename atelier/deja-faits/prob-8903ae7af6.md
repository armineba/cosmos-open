# Se servir de l'air ralenti derrière une éolienne

- format : 1
- identifiant : prob-8903ae7af6
- cible A : wind farm wake [K1853562]
- source B : distributed propulsion [K461196]
- intermédiaires : actuator disk [K33793] ; actuator disk model [K33794]
- publications communes : 0
- attendues au hasard : 0,0024
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Une hélice d'avion placée dans l'air déjà ralenti par l'appareil demande moins d'énergie. L'air ralenti derrière une éolienne peut-il servir, lui aussi, au lieu d'être seulement évité ?

## Question in English

An aircraft propeller placed in air already slowed by the airframe needs less energy. Can the slowed air behind a wind turbine also be used, instead of only being avoided?

## Pourquoi

Même physique des deux côtés : un disque qui prend ou donne de l'élan à l'air. Les deux métiers utilisent le même modèle (le disque actuateur) sans se lire.

Hypothèse : les outils qui placent les hélices sur une aile aideraient à placer de petites machines dans le sillage des grandes.

## Déjà connu

Rien de noté à la lecture de la carte. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,0024 attendue au hasard (1 025 publications pour A, 730 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : sillage et disposition des parcs éoliens, aérodynamique des éoliennes × propulsion répartie, ingestion de couche limite, hélices contrarotatives : 0 publication commune (0,5 attendue au hasard, donc l'absence prouve peu).
- Ponts : actuator disk (13 publications avec A, 10 avec B) ; actuator disk model (44 publications avec A, 14 avec B).

## Réserve

Une hélice donne de l'énergie à l'air, une éolienne en prend : le gain de l'avion peut disparaître.

## Comment tester

Un calcul simple avant tout : le gain survit-il quand la machine prend de l'énergie au lieu d'en donner ? Le reste est inconnu.

## À lire

- « Benefits of collocating vertical-axis and horizontal-axis wind turbines in large wind farms » (2016), https://doi.org/10.1002/we.1990 (trouvé par le contrôle)
- W2406935772 (2016) « The flow upstream of a row of aligned wind turbine rotors and its effect on power production »
- W4399490131 (2024) « Numerical Investigation of Atmospheric Boundary Layer Control in Wind Farms with Multirotor Systems »
- W4380487155 (2023) « Numerical Investigation of High-Lift Propeller Positions for a Distributed Propulsion System »
- W4283215962 (2022) « CFD Investigation of High-Lift Propeller Positions for a Distributed Propulsion System »

## Sources

- Lecture de la carte COSMOS du 2026-12-21
