# Un prix de référence commun à deux marchés voisins du même jour

- format : 1
- identifiant : prob-eab29412dd
- cible A : microstructure noise [K1055064]
- source B : multi-sensor fusion [K1096305]
- intermédiaires : asynchronous observations [K125002] ; kalman filter [K893720]
- publications communes : 0
- attendues au hasard : 0,039
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-962cc918ab

État du moment et tentatives : voir [la liste](README.md).

## Question

Pour le courant vendu dans la journée entre deux pays voisins, un prix de référence calculé en combinant les deux marchés, qui ne cotent ni aux mêmes instants ni au même pas de temps, est-il plus stable que le dernier prix échangé ?

## Question in English

For power traded intraday between two neighbouring countries, is a reference price built by combining both markets, which quote neither at the same instants nor on the same time step, more stable than the last traded price?

## Pourquoi

Plusieurs marchés cotent le même bien à des instants différents, chacun avec son bruit : il existe un prix caché à retrouver.

## Déjà connu

Le prix caché derrière plusieurs cotations bruitées est publié en finance depuis vingt ans, au filtre de Kalman (Menkveld, Koopman et Lucas, « Modelling Round-the-Clock Price Discovery for Cross-Listed Stocks Using State Space Methods », Journal of Business and Economic Statistics 25(2), 2007 : https://research.vu.nl/en/publications/modelling-round-the-clock-price-discovery-for-cross-listed-stocks/). Le rapprochement entre filtrage d'état, fusion de capteurs et négoce algorithmique est écrit en 2025 : « State Space Filtering, Sensor Fusion, and Algorithmic Trading: An Integrated Statistical and Machine Learning Framework for Financial Time Series Forecasting », W7216597524.

Ce qui n'est pas apparu dans ces recherches : l'application aux marchés d'électricité couplés en cours de journée, où les heures de cotation et les pas de temps diffèrent d'un pays à l'autre.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,039 attendue au hasard (1 067 publications pour A, 11 312 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : bruit de microstructure, découverte des prix, données à haute fréquence × fusion de capteurs : 2 publications communes au lieu de 9 attendues au hasard, dont une de 2025 sur le sujet même.
- Ponts : asynchronous observations (18 publications avec A, 2 avec B) ; kalman filter (19 publications avec A, 383 avec B).

## Réserve

Ce qui reste est une mesure, pas une idée. Le détour par la robotique est à abandonner : l'outil existe déjà en finance.

## Comment tester

inconnu

## À lire

- « Modelling Round-the-Clock Price Discovery for Cross-Listed Stocks Using State Space Methods » (2007), https://research.vu.nl/en/publications/modelling-round-the-clock-price-discovery-for-cross-listed-stocks/
- W7216597524 (2025) « State Space Filtering, Sensor Fusion, and Algorithmic Trading: An Integrated Statistical and Machine Learning Framework for Financial Time Series Forecasting »
- W3121547986 (2011) « Volatility and covariation of financial assets: A high-frequency analysis »
- W1598822445 (2005) « Noise reduced realized volatility: a kalman filter approach »

## Sources

- prob-962cc918ab
- controle-04062eb8acd2b3902707edecf0205fed
