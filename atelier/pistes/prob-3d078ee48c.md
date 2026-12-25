# Refus d'assurance des agriculteurs et ventes à l'avance des petits producteurs

- format : 1
- identifiant : prob-3d078ee48c
- cible A : futures markets [K655349]
- source B : insurance adoption [K836969]
- intermédiaires : basis risk [K156157] ; agricultural risk management [K53199]
- publications communes : 0
- attendues au hasard : 0,014
- citations entre A et B : 13
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-50f422a4d6

État du moment et tentatives : voir [la liste](README.md).

## Question

Le refus d'assurance mesuré chez les agriculteurs, quand la couverture suit mal leurs pertes, prévoit-il mieux que les modèles actuels quels petits producteurs d'électricité renouvelable vendent à l'avance ?

## Question in English

Does farmers' measured refusal of insurance, when cover tracks their losses poorly, predict better than current models which small renewable producers sell forward?

## Pourquoi

Le même mécanisme des deux côtés : quand la couverture suit mal la perte réelle, on renonce à se couvrir. Côté agricole, ce refus est mesuré par expérience de terrain ; côté énergie, il est supposé.

## Déjà connu

Le mot du métier est « basis risk », et son effet sur le refus d'assurance est mesuré. Côté marché à terme, qui se couvre et comment cela fixe la prime porte le nom de « hedging pressure ». Référence la plus proche : « Do farmers care about basis risk? Evidence from a field experiment in India », 2019 — https://doi.org/10.1016/j.crm.2019.100201

Ce qui n'est pas apparu dans ces recherches : transposer la courbe de refus mesurée chez les agriculteurs aux petits producteurs renouvelables, et en tirer la prime à terme.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,014 attendue au hasard (8 169 publications pour A, 519 pour B).
- Citations entre les deux bouts : 13.
- Variantes de mots contrôlées : marchés et contrats à terme × adoption d'assurance, assurance indicielle, micro-assurance : 4 publications communes, pour 19 159 et 4 135 (242 si on ajoute « basis risk », le pont lui-même).
- Attendues au hasard pour ces variantes : 0,25 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,25 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : basis risk (58 publications avec A, 17 avec B) ; agricultural risk management (81 publications avec A, 92 avec B).

## Réserve

La littérature du marché à terme explique déjà qui se couvre sans passer par l'agriculture, et les positions par type d'acteur sont rarement publiques.

## Comment tester

Il faut des données de position par type d'acteur. Le reste est inconnu.

## À lire

- « Do farmers care about basis risk? Evidence from a field experiment in India » (2019), https://doi.org/10.1016/j.crm.2019.100201
- W1982259326 (1983) « Optimal hedging in the futures market under price uncertainty »
- W1967491397 (1993) « Optimal hedging in a futures market with background noise and basis risk »
- W2490971495 (2016) « Adoption and impact of index-insurance and credit for smallholder farmers in developing countries »
- W3119722528 (2021) « Dynamics of informal risk sharing in collective index insurance »

## Sources

- prob-50f422a4d6
- controle-496a33622c4b1ff020b1d5998a266874
