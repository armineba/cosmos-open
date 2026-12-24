# Éoliennes arrêtées pour les chauves-souris

- format : 1
- identifiant : prob-58f17ba26b
- cible A : wind energy development [K1853450]
- source B : carcass persistence [K236249]
- intermédiaires : bat mortality [K156735] ; wind turbine collisions [K1853944]
- publications communes : 0
- attendues au hasard : 0,0015
- citations entre A et B : 44
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Pour protéger les chauves-souris, des éoliennes s'arrêtent certaines nuits douces à vent faible, selon des seuils publics. La prévision de production l'oublie-t-elle, et cela crée-t-il un écart entre le prix de la veille et celui du jour même ?

## Question in English

To protect bats, wind turbines stop on some mild nights with weak wind, following public thresholds. Do wind forecasts miss this, creating a gap between day-ahead and intraday prices?

## Pourquoi

Le lien est une règle d'exploitation, pas un mot : pour protéger les chauves-souris, des parcs s'arrêtent la nuit, par vent faible et temps doux, en saison de migration. Les biologistes mesurent la perte d'énergie ; aucune publication de la base ne la relie à la prévision ou au prix.

Hypothèse du lecteur, écrite avant tout essai : ces arrêts suivent des seuils publics (vent, température, heure, saison) : ils créeraient une erreur répétée et prévisible de la prévision éolienne certaines nuits d'août à octobre, donc un écart entre le prix de la veille et l'intrajour.

## Déjà connu

Côté production, le lien existe : 10 publications communes, dont « National-scale impacts on wind energy production under curtailment scenarios to reduce bat fatalities » (2022). L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,0015 attendue au hasard (3 290 publications pour A, 143 pour B).
- Citations entre les deux bouts : 44.
- Variantes de mots contrôlées : prévision éolienne, marché et prix de l'électricité, équilibrage, prix négatifs, services système, flexibilité × mortalité, activité et migration des chauves-souris, migration des oiseaux : 0 publication commune, pour 75 408 et 37 132 (9 attendues au hasard). Côté production, le lien existe : 10 publications communes (« National-scale impacts on wind energy production under curtailment scenarios to reduce bat fatalities », 2022).
- Ponts : bat mortality (32 publications avec A, 15 avec B) ; wind turbine collisions (31 publications avec A, 7 avec B).

## Réserve

Les arrêts tombent par vent faible, quand l'éolien produit peu : le volume est peut-être trop petit pour bouger un prix. Les deux bouts se citent (44 citations).

## Comment tester

Chiffrer d'abord le volume arrêté. Le reste est inconnu.

## À lire

- W2147064831 (2001) « Avian Collisions with Wind Turbines: A Summary of Existing Studies and Comparisons to Other Sources of Avian Collision Mortality in the United States »
- W1935183989 (2014) « Home range and resource selection by GPS‐monitored adult golden eagles in the Columbia Plateau Ecoregion: Implications for wind power development »
- W2035326470 (2012) « Scavenger removal: Bird and bat carcass persistence in a tropical wind farm »
- W2767672412 (2017) « Scavenger removal of bird carcasses at simulated wind turbines: Does carcass type matter? »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_coeur_relues_2026-12-22.json`, rang 126 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »
