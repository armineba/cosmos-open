# Capteurs sur les lignes électriques : ce qu'y perd une usine qui change l'électricité en gaz

- format : 1
- identifiant : prob-df4d9f2e2d
- cible A : power-to-gas [K1332399]
- source B : dynamic line rating [K485180]
- intermédiaires : wind power curtailment [K1853682] ; renewable energy curtailment [K1435197]
- publications communes : 0
- attendues au hasard : 0,015
- citations entre A et B : 42
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-46330b7c80

État du moment et tentatives : voir [la liste](README.md).

## Question

Quand des capteurs laissent les lignes porter plus de courant par grand vent, combien d'heures de courant presque gratuit disparaissent pour une usine qui transforme l'électricité en gaz, et son équilibre financier y survit-il ?

## Question in English

When sensors let power lines carry more current in strong wind, how many near-free hours disappear for a power-to-gas plant, and does its business case survive?

## Pourquoi

Les deux répondent au même surplus : l'électricité éolienne que le réseau ne peut pas évacuer. Donner plus de capacité à la ligne fait disparaître le surplus dont vit l'électrolyseur, au moment même où il apparaît.

## Déjà connu

La capacité dynamique des lignes est un champ installé sous le nom « dynamic line rating », et la baisse d'écrêtement qu'elle apporte est chiffrée depuis dix ans. Référence la plus proche : « Dynamic Line Rating: Report to Congress », U.S. Department of Energy, 2019 — https://www.energy.gov/sites/prod/files/2019/08/f66/Congressional_DLR_Report_June2019_final_508_0.pdf

Ce qui n'est pas apparu dans ces recherches : un chiffrage de l'effet de ces capteurs sur le nombre d'heures bon marché dont dépend un électrolyseur.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,015 attendue au hasard (5 559 publications pour A, 848 pour B).
- Citations entre les deux bouts : 42.
- Variantes de mots contrôlées : power-to-gas, hydrogène vert, électrolyse × capacité dynamique ou thermique des lignes : 1 publication commune (2026), pour 107 391 et 1 571 publications.
- Attendues au hasard pour ces variantes : 0,54 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,54 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : wind power curtailment (130 publications avec A, 29 avec B) ; renewable energy curtailment (79 publications avec A, 24 avec B).

## Réserve

Les gestionnaires de réseau installent ces capteurs lentement, et de nouvelles lignes peuvent faire le même effet : l'ordre de grandeur reste à établir.

## Comment tester

inconnu

## À lire

- « Dynamic Line Rating: Report to Congress » (2019), https://www.energy.gov/sites/prod/files/2019/08/f66/Congressional_DLR_Report_June2019_final_508_0.pdf
- W2012023122 (2015) « Power-to-gas plants and gas turbines for improved wind energy dispatchability: Energy and economic assessment »
- W2079198597 (2015) « Role of power-to-gas in an integrated gas and electricity system in Great Britain »
- W3083560215 (2020) « Coordinated operation of reconfigurable networks with dynamic line rating for optimal utilization of renewable generation »
- W2400135720 (2016) « Cost/benefit analysis of transmission grid expansion to enable further integration of renewable electricity generation in Austria »

## Sources

- prob-46330b7c80
- controle-78ac17a1cf3c022e41a3d0ba813624b1
