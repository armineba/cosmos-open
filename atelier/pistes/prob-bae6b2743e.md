# Oléoduc froid et lent : le prix local monte-t-il avant l'arrêt ?

- format : 1
- identifiant : prob-bae6b2743e
- cible A : oil supply [K1184874]
- source B : wax deposition [K1839490]
- intermédiaires : oil pipelines [K1184519] ; oil transportation [K1184908] ; crude oil production [K387887]
- publications communes : 0
- attendues au hasard : 0,1
- citations entre A et B : 3
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-618e8c167b

État du moment et tentatives : voir [la liste](README.md).

## Question

Quand le froid et un faible débit menacent de boucher un oléoduc, le prix du pétrole de cette région monte-t-il déjà avant l'arrêt ?

## Question in English

When cold weather and low flow threaten to block a crude pipeline, does that region's oil price rise before the shutdown?

## Pourquoi

La paraffine se dépose quand le brut refroidit et que le débit baisse, jusqu'à bloquer la conduite. Froid et débit sont publics ; l'arrêt, lui, fait un manque d'offre local.

## Déjà connu

La physique est un champ très établi, nommé « flow assurance » et « wax deposition », avec ses revues et ses congrès annuels (par exemple AIChE Annual Meeting 2019, « Modelling Ice and Wax Deposition in a Pipeline in the Arctic Environment »). Référence la plus proche : « (383a) Modelling Ice and Wax Deposition in a Pipeline in the Arctic Environment », AIChE Annual Meeting, 2019 — https://aiche.org/conferences/aiche-annual-meeting/2019/proceeding/paper/383a-modelling-ice-and-wax-deposition-pipeline-arctic-environment

Ce qui n'est pas apparu dans ces recherches : aucun travail lu ne relie ces conditions au prix d'une région, ni n'en fait un signal daté.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,1 attendue au hasard (7 969 publications pour A, 3 981 pour B).
- Citations entre les deux bouts : 3.
- Variantes de mots contrôlées : offre, prix et marché du pétrole × dépôts de paraffine, point d'écoulement, flow assurance : 1 publication commune (2025, hors sujet), pour 74 300 et 12 722.
- Attendues au hasard pour ces variantes : 3 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 3 attendues au hasard, l'absence ne prouve que peu de chose.
- Ponts : oil pipelines (76 publications avec A, 136 avec B) ; oil transportation (67 publications avec A, 30 avec B) ; crude oil production (165 publications avec A, 37 avec B).

## Réserve

Peu d'événements par an ; il faut des débits et des températures publics au pas de temps utile.

## Comment tester

Il faut des débits et des températures publics. Le reste est inconnu.

## À lire

- W2010775197 (1990) « Mineral Depletion, with Special Reference to Petroleum »
- W1498548936 (2012) « Crude reality: petroleum in world history »
- W2029952570 (1991) « Wax precipitation from North Sea crude oils. 4. Thermodynamic modeling »
- W1997701304 (2010) « A fundamental model of wax deposition in subsea oil pipelines »

## Sources

- prob-618e8c167b
- controle-7d46562b02
- Projet COSMOS, questions resserrées du 2026-12-22, piste ef-155 (hors dépôt)
