# Bulletin météo d'aéroport corrigé : la prévision du parc éolien voisin est-elle fausse ?

- format : 1
- identifiant : prob-b79fe8aab6
- cible A : wind energy potential [K1853476]
- source B : airport meteorology [K58286]
- intermédiaires : wind shear [K1853777] ; seasonal wind variability [K1507214]
- publications communes : 0
- attendues au hasard : 0,029
- citations entre A et B : 10
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-06f4dfe0c9

État du moment et tentatives : voir [la liste](README.md).

## Question

Quand un prévisionniste d'aéroport corrige son bulletin, est-ce que cela annonce, avant la mise à jour des modèles, que la prévision de production du parc voisin est fausse ?

## Question in English

When an airport forecaster amends a bulletin, does that announce, before the models are updated, that the nearby wind farm's production forecast is wrong?

## Pourquoi

Même phénomène mesuré par deux métiers : le vent près du sol. Un bulletin d'aéroport est corrigé par une personne, à une heure connue, et publié.

## Déjà connu

La forme large de cette question est déjà traitée : voir [la page large](../deja-faits/prob-06f4dfe0c9.md). Cette piste laisse de côté le solaire. Elle garde un cas plus étroit : la prévision de production du parc éolien voisin de l'aéroport. Ce cas reste à contrôler.

Corriger une prévision éolienne de court terme avec des observations locales est un champ installé, le post-traitement, mais calé sur des mesures de lidar, pas sur des bulletins d'aéroport. Référence la plus proche : « The smoother the better? A comparison of six post-processing methods to improve short-term offshore wind power forecasts in the Baltic Sea », 2021 — https://doi.org/10.5194/wes-6-1205-2021

Ce qui n'est pas apparu dans ces recherches : la correction de bulletin elle-même — un geste humain, horodaté et public — prise comme signal d'erreur de la prévision de production.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,029 attendue au hasard (9 917 publications pour A, 924 pour B).
- Citations entre les deux bouts : 10.
- Variantes de mots contrôlées : prévision et potentiel éolien × météo d'aéroport, brouillard, cisaillement à basse altitude : 0 publication commune, pour 20 362 et 2 645 ; ressource éolienne × aéroports au sens large : 4.
- Attendues au hasard pour ces variantes : 0,17 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,17 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : wind shear (131 publications avec A, 88 avec B) ; seasonal wind variability (145 publications avec A, 6 avec B).

## Réserve

Le second intermédiaire est mince (6 publications avec B) ; il faut l'historique des corrections, qui n'est pas toujours archivé.

## Comment tester

inconnu

## À lire

- « The smoother the better? A comparison of six post-processing methods to improve short-term offshore wind power forecasts in the Baltic Sea » (2021), https://doi.org/10.5194/wes-6-1205-2021
- W2481675536 (2018) « Wind Energy: Renewable Energy and the Environment »
- W2073708598 (1982) « The Joint Airport Weather Studies Project »
- W2806295755 (2018) « Wind Hazard and Turbulence Monitoring at Airports with Lidar, Radar, and Mode-S Downlinks: The UFO Project »

## Sources

- prob-06f4dfe0c9
- controle-66793ec5dca9d437831f4bebd3537b94
