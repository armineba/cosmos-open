# Garder tous les réglages qui collent aux prix de l'électricité

- format : 1
- identifiant : prob-eaec49544d
- cible A : martingale method [K1012205]
- source B : model calibration [K1073853]
- intermédiaires : option pricing [K1200507] ; european options [K559564]
- publications communes : 0
- attendues au hasard : 0,21
- citations entre A et B : 81
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-b8f1742b75

État du moment et tentatives : voir [la liste](README.md).

## Question

Si l'on garde tous les réglages qui collent aux prix passés de l'électricité au lieu d'en choisir un, obtient-on une fourchette de valeur assez serrée pour décider de la taille d'une position ?

## Question in English

If we keep every parameter set that fits past electricity prices instead of picking one, do we get a value range tight enough to size a position?

## Pourquoi

Même problème inverse mal posé des deux côtés : plusieurs jeux de paramètres reproduisent aussi bien les données. Les hydrologues les gardent tous ; la finance en choisit souvent un.

## Déjà connu

La forme large de cette question est déjà traitée : voir [la page large](../deja-faits/prob-b8f1742b75.md). Cette piste laisse de côté le prix d'une option ou d'un stockage. Elle garde un critère précis : la fourchette est-elle assez serrée pour décider de la taille d'une position ? Ce point reste à contrôler.

La finance appelle cela « calibration risk » / « model risk » et l'hydrologie « equifinality », avec sa méthode GLUE : les deux vocabulaires existent et ne se rencontrent pas dans ce qui a été lu. Référence la plus proche : « Quantifying the Model Risk Inherent in the Calibration and Recalibration of Option Pricing Models », 2018 — https://arxiv.org/abs/1810.09112

Ce qui n'est pas apparu dans ces recherches : la façon de faire des hydrologues, appliquée à un modèle de prix de l'électricité, et la fourchette qui en sort.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,21 attendue au hasard (1 104 publications pour A, 58 767 pour B).
- Citations entre les deux bouts : 81.
- Variantes de mots contrôlées : prix d'options, volatilité stochastique, courbe à terme, volatilité implicite × équifinalité, méthode GLUE, calage de modèle hydrologique : 0 publication commune, pour 55 420 et 40 807 (7 attendues au hasard). Avec « parameter uncertainty » : 116.
- Ponts : option pricing (100 publications avec A, 887 avec B) ; european options (37 publications avec A, 135 avec B).

## Réserve

Deux requêtes seulement et un mot-clé très général : l'absence est faible ici, et les termes bayésiens voisins (moyenne bayésienne de modèles en valorisation d'options) n'ont pas été testés.

## Comment tester

inconnu

## À lire

- « Quantifying the Model Risk Inherent in the Calibration and Recalibration of Option Pricing Models » (2018), https://arxiv.org/abs/1810.09112
- W2062036385 (1995) « Toward the Theory of Pricing of Options of Both European and American Types. I. Discrete time »
- W3123371492 (2010) « Option pricing with quadratic volatility: a revisit »
- W297795963 (2006) « The Volatility Surface: A Practitioner's Guide »

## Sources

- prob-b8f1742b75
- controle-5cfa9da9be3ad5d963adc317865c8946
