# Onduleurs qui soutiennent le réseau et prix négatifs

- format : 1
- identifiant : prob-6bfc71e617
- cible A : electricity regulation [K511158]
- source B : inverter-based resources [K860644]
- intermédiaires : renewable energy integration [K1435248] ; distributed generation [K460917]
- publications communes : 0
- attendues au hasard : 0,13
- citations entre A et B : 22
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Dans une zone pauvre en grosses machines tournantes, l'opérateur du réseau limite le solaire et l'éolien. Si un parc passe à des onduleurs capables de soutenir le réseau, cette limite tombe-t-elle, et les prix négatifs de la zone changent-ils ?

## Question in English

Where few spinning machines support the grid, operators limit solar and wind. If a plant switches to grid-forming inverters, is that limit lifted, and does the frequency of negative prices in the area change?

## Pourquoi

Contrainte réelle : une zone faible en machines tournantes oblige l'opérateur à limiter les onduleurs, et cela a un prix.

Hypothèse du lecteur, écrite avant tout essai : le passage d'un parc en mode formeur de réseau lèverait une limite locale de production, donc changerait la fréquence des prix négatifs dans la zone.

## Déjà connu

Les marchés d'inertie sont un sujet connu des praticiens. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,13 attendue au hasard (7 339 publications pour A, 5 413 pour B).
- Citations entre les deux bouts : 22.
- Variantes de mots contrôlées : négoce, régulation, marché et prix de l'électricité × onduleurs formeurs de réseau, inertie virtuelle : 10 publications communes, pour 65 348 et 15 351 (vaut aussi pour le rang 20).
- Attendues au hasard pour ces variantes : 3 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 3 attendues au hasard, l'absence ne prouve que peu de chose.
- Ponts : renewable energy integration (99 publications avec A, 1006 avec B) ; distributed generation (181 publications avec A, 733 avec B).

## Réserve

Les intermédiaires sont très généraux. À reformuler avant de chercher.

## Comment tester

inconnu

## À lire

- W2071825905 (2003) « Distributed generation: Semantic hype or the dawn of a new era? »
- W616105625 (2013) « Evolution of Global Electricity Markets: New paradigms, new challenges, new approaches »
- W2148071400 (2014) « Oscillation Damping of a Distributed Generator Using a Virtual Synchronous Generator »
- W2116057333 (2011) « Stabilization of a power system with a distributed generator by a Virtual Synchronous Generator function »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_ef_relues.json`, rang 96 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »
