# Réserve du réseau électrique : la prédiction conforme face à la règle de l'opérateur

- format : 1
- identifiant : prob-1c7e1deb2d
- cible A : operating reserves [K1195531]
- source B : conformal prediction [K343607]
- intermédiaires : probabilistic forecasting [K1349630] ; forecast uncertainty [K629407]
- publications communes : 0
- attendues au hasard : 0,016
- citations entre A et B : 0
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Un réseau électrique garde une réserve pour couvrir les erreurs de prévision. La prédiction conforme, une méthode qui promet une fréquence de réussite, donne-t-elle une réserve plus juste que la règle de l'opérateur, et l'écart entre les deux annonce-t-il le prix de la réserve ?

## Question in English

Grids hold reserves to cover forecast errors. Does conformal prediction, which guarantees a coverage rate, size them better than the operator's rule, and does the gap between the two announce tension on reserve prices?

## Pourquoi

Les deux répondent à la même question : quelle marge prendre pour couvrir l'erreur de prévision avec une fréquence promise ? La prédiction conforme tient cette promesse sans supposer de loi de probabilité.

Hypothèse : une réserve calée par prédiction conforme, réajustée chaque jour sur les erreurs récentes, donnerait un besoin de réserve plus juste que la règle de l'opérateur ; l'écart entre les deux annoncerait la tension sur le prix de la réserve.

## Déjà connu

Déjà fait pour la prévision de charge, de prix et d'éolien : 61 publications communes. Avec les réserves : 4, toutes de 2025 et 2026. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,016 attendue au hasard (1 055 publications pour A, 4 682 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : réserves d'exploitation, réserve tournante, besoin de réserve, équilibrage, services système, engagement des centrales × prédiction conforme : 4 publications communes, toutes de 2025 et 2026, pour 28 862 et 5 094. Avec la prévision (charge, prix, éolien) : 61.
- Attendues au hasard pour ces variantes : 0,47 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,47 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : probabilistic forecasting (14 publications avec A, 106 avec B) ; forecast uncertainty (14 publications avec A, 155 avec B).

## Réserve

C'est le prochain lien évident : il arrivera vite aux réserves. Nouveauté courte.

## Comment tester

inconnu

## À lire

- « Adaptive Calibration of Day-Ahead Flexibility Reserve Requirements Under Distribution Shift » (2026), https://arxiv.org/abs/2610.16075 (trouvé par le contrôle)
- W2157578968 (2009) « Potential benefits of a dedicated probabilistic rapid ramp event forecast tool »
- W2113975156 (2011) « Quantile-copula density forecast for wind power uncertainty modeling »
- W4392506792 (2024) « Probabilistic day-ahead prediction of PV generation. A comparative analysis of forecasting methodologies and of the factors influencing accuracy »
- W4308369811 (2022) « Ensemble Conformalized Quantile Regression for Probabilistic Time Series Forecasting »

## Sources

- Lecture de la carte COSMOS du 2026-12-21
