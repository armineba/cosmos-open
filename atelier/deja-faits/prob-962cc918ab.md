# Retrouver le vrai prix comme un robot retrouve sa position

- format : 1
- identifiant : prob-962cc918ab
- cible A : microstructure noise [K1055064]
- source B : multi-sensor fusion [K1096305]
- intermédiaires : asynchronous observations [K125002] ; kalman filter [K893720]
- publications communes : 0
- attendues au hasard : 0,039
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Un robot combine des capteurs qui se trompent un peu et ne mesurent pas au même instant. La même méthode peut-elle retrouver le vrai prix d'un bien coté sur plusieurs marchés à des moments différents ?

## Question in English

A robot combines sensors that are slightly wrong and do not measure at the same instant. Can the same method recover the true price of a good quoted on several markets at different times?

## Pourquoi

Même problème d'estimation : une valeur cachée, vue par plusieurs mesures bruitées et décalées. La robotique sait corriger une mesure arrivée en retard.

Hypothèse : pour l'électricité intrajour de deux pays voisins, la fusion donnerait un prix de référence plus stable que le dernier échange.

## Déjà connu

La finance a déjà ses propres méthodes pour les données décalées (15 publications communes). Une publication de 2025 porte sur le sujet même. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,039 attendue au hasard (1 067 publications pour A, 11 312 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : bruit de microstructure, découverte des prix, données à haute fréquence × fusion de capteurs : 2 publications communes au lieu de 9 attendues au hasard, dont une de 2025 sur le sujet même.
- Ponts : asynchronous observations (18 publications avec A, 2 avec B) ; kalman filter (19 publications avec A, 383 avec B).

## Réserve

La finance a déjà ses propres méthodes pour les données décalées : un nouvel outil doit faire mieux qu'elles, pas seulement marcher.

## Comment tester

inconnu

## À lire

- « Modelling Round-the-Clock Price Discovery for Cross-Listed Stocks Using State Space Methods » (2007), https://research.vu.nl/en/publications/modelling-round-the-clock-price-discovery-for-cross-listed-stocks/ (trouvé par le contrôle)
- W3121547986 (2011) « Volatility and covariation of financial assets: A high-frequency analysis »
- W1598822445 (2005) « Noise reduced realized volatility: a kalman filter approach »
- W1596596805 (1992) « Data fusion in robotics and machine intelligence »
- W2574700614 (2017) « Multi-sensor fusion approach with fault detection and exclusion based on the Kullback–Leibler Divergence: Application on collaborative multi-robot system »

## Sources

- Lecture de la carte COSMOS du 2026-12-21
