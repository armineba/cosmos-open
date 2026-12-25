# Une même erreur météo pour le vent et les récoltes

- format : 1
- identifiant : prob-6b021bba35
- cible A : wind speed forecasting [K1853820]
- source B : crop yield prediction [K385060]
- intermédiaires : weather forecasting [K1840968] ; meteorological parameters [K1045975] ; meteorological observations [K1045971]
- publications communes : 0
- attendues au hasard : 0,4
- citations entre A et B : 144
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

La même météo fait tourner les éoliennes et pousser les récoltes. Une erreur de prévision sur une saison touche-t-elle en même temps l'électricité et les cultures qui servent au biogaz et à l'éthanol, sans que personne ne compte ce risque commun ?

## Question in English

The same weather drives wind power and crops. Does one seasonal forecast error hit both electricity and energy crops (biogas, ethanol), a shared risk that nobody accounts for?

## Pourquoi

Même cause en amont : la même météo fait la production éolienne et la récolte. Mais une partie du lien vient seulement des mêmes méthodes d'apprentissage.

Hypothèse : une même erreur de prévision saisonnière toucherait à la fois l'électricité et les cultures énergétiques (biogaz, éthanol), un risque commun non compté.

## Déjà connu

3 publications communes avec des mots voisins, aucune ne traite des deux ensemble. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,4 attendue au hasard (6 567 publications pour A, 18 982 pour B).
- Citations entre les deux bouts : 144.
- Variantes de mots contrôlées : prévision éolienne et prévision de prix × prévision de rendement agricole : 3 publications communes (aucune ne traite des deux ensemble), pour 21 115 et 28 504.
- Attendues au hasard pour ces variantes : 2 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 2 attendues au hasard, l'absence ne prouve que peu de chose.
- Ponts : weather forecasting (225 publications avec A, 269 avec B) ; meteorological parameters (124 publications avec A, 274 avec B) ; meteorological observations (155 publications avec A, 607 avec B).

## Réserve

Une partie du lien vient seulement des mêmes méthodes d'apprentissage. Les deux bouts se citent déjà (144 citations).

## Comment tester

inconnu

## À lire

- « Assessing the resilience of global grain supplies to compound climatic and non-climatic shocks », https://pure.iiasa.ac.at/id/eprint/21583/1/journal.pclm.0000825.pdf (trouvé par le contrôle)
- W2287279778 (2016) « Wind Speed Prediction Using a Univariate ARIMA Model and a Multivariate NARX Model »
- W4367693671 (2023) « A transformer-based deep neural network with wavelet transform for forecasting wind speed and wind energy »
- W1975226273 (2014) « Machine learning approach for forecasting crop yield based on climatic parameters »

## Sources

- Lecture de la carte COSMOS du 2026-12-21
