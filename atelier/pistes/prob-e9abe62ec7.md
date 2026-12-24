# Alerte de météo d'incendie et écart de prix, avant l'annonce de coupure

- format : 1
- identifiant : prob-e9abe62ec7
- cible A : energy efficiency programs [K530754]
- source B : public safety power shutoffs [K1377005]
- intermédiaires : investor-owned utilities [K861488] ; california public utilities commission [K224329]
- publications communes : 0
- attendues au hasard : 0,0011
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-c05f988794

État du moment et tentatives : voir [la liste](README.md).

## Question

Une alerte de météo d'incendie publiée un ou deux jours à l'avance fait-elle bouger l'écart de prix entre deux zones avant même l'annonce de la coupure ?

## Question in English

Does a fire-weather alert issued a day or two ahead move the price gap between two zones even before the shutoff is announced?

## Pourquoi

Par temps sec et venteux, l'opérateur coupe des lignes à l'avance, après une annonce publique : l'alerte météo précède l'annonce, et l'annonce précède la coupure.

## Déjà connu

Les conséquences économiques des coupures préventives sont étudiées (Horing & Sue Wing, modèle d'équilibre général ; « Balancing Wildfire Risk and Power Outages through Optimized Power Shut-Offs », arXiv:2004.07156, 2020), mais du côté du coût pour les ménages et l'économie, pas des prix de gros. Référence la plus proche : « Economic Consequences of Wildfire Adaptation: Public Safety Power Shutoffs in California », Horing & Sue Wing — https://www.pches.psu.edu/stories/jill-horing-best-paper-award/Horing_Sue_Wing_PSPS.pdf

Ce qui n'est pas apparu dans ces recherches : l'alerte comme signal daté sur l'écart de prix entre zones, avant l'annonce de coupure.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,0011 attendue au hasard (2 779 publications pour A, 121 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : marché et prix de l'électricité, prix nodal, congestion, services système, effacement × coupures préventives, fumée, risque et météo d'incendie : 11 publications communes (5 attendues au hasard), dont un rapport de 2023 sur les incendies, le solaire, les réserves et les prix ; avec les coupures préventives elles-mêmes, 2 seulement.
- Ponts : investor-owned utilities (35 publications avec A, 8 avec B) ; california public utilities commission (16 publications avec A, 6 avec B).

## Réserve

Peu d'événements, surtout en Californie ; les dossiers de régulateurs et les contrats d'assurance sont hors de portée d'une recherche publique.

## Comment tester

inconnu

## À lire

- W2808814826 (2018) « The Cost of Saving Electricity Through Energy Efficiency Programs Funded by Utility Customers: 2009–2015 »
- W2186283822 (2008) « Market Segmentation and Energy Efficiency Program Design »
- W3106571499 (2020) « Toward a political economy of public safety power shutoff: Politics, ideology, and the limits of regulatory choice in California »
- W6991778788 (2022) « Infrastructure, Finance & the Law in an Era of Catastrophic Fire »

## Sources

- prob-c05f988794
- controle-3b9e1a44a7
- Projet COSMOS, questions resserrées du 2026-12-22, piste coeur1-176 (hors dépôt)
