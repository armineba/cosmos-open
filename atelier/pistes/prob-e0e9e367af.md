# Sol sec : la prévision de consommation du soir se trompe-t-elle plus ?

- format : 1
- identifiant : prob-e0e9e367af
- cible A : solar radiation modeling [K1580372]
- source B : vapor pressure deficit [K1801728]
- intermédiaires : solar radiation [K1580341] ; global radiation [K688035] ; diffuse radiation [K444352]
- publications communes : 0
- attendues au hasard : 0,065
- citations entre A et B : 71
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-ce2e2ba36f

État du moment et tentatives : voir [la liste](README.md).

## Question

Après plusieurs semaines sans pluie, la prévision de consommation du soir se trompe-t-elle davantage, et l'humidité du sol des semaines passées corrige-t-elle cette erreur mieux que la température et l'humidité de l'air seules ?

## Question in English

After several dry weeks, is the evening demand forecast more wrong, and does the previous weeks' soil moisture correct that error better than temperature and air humidity alone?

## Pourquoi

Un sol sec n'évapore plus : l'énergie reçue chauffe l'air. L'effet porte une mémoire de plusieurs semaines, que les prévisions de charge vues dans les recherches du 2026-12-22 n'ont pas.

## Déjà connu

L'humidité est déjà entrée dans les modèles de demande, et le couplage sol-température est un champ à part. Référence la plus proche : « The critical role of humidity in modeling summer electricity demand across the United States », Nature Communications, 2020 (la température seule sous-estime de 10 à 15 % la demande de froid) — https://doi.org/10.1038/s41467-020-15393-8

Ce qui n'est pas apparu dans ces recherches : l'humidité du sol des semaines passées comme variable de prévision de la charge, et l'erreur qu'elle corrigerait sur la pointe du soir.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,065 attendue au hasard (1 691 publications pour A, 11 918 pour B).
- Citations entre les deux bouts : 71.
- Variantes de mots contrôlées : demande, prévision de charge, marché et prix de l'électricité, pointe × déficit de vapeur, humidité du sol, couplage sol-atmosphère, sécheresse éclair, demande évaporative : 14 publications communes au lieu de 69 attendues au hasard ; les 14 titres lus parlent de serres, d'irrigation, de nivellement, de câbles enterrés ou de climat, aucun de l'effet du sol sec sur la charge du réseau ou sur le prix.
- Ponts : solar radiation (113 publications avec A, 688 avec B) ; global radiation (178 publications avec A, 110 avec B) ; diffuse radiation (126 publications avec A, 60 avec B).

## Réserve

Un prévisionniste commercial s'en sert peut-être sans l'avoir publié. Les deux bouts se citent (71).

## Comment tester

inconnu

## À lire

- « The critical role of humidity in modeling summer electricity demand across the United States » (2020), https://doi.org/10.1038/s41467-020-15393-8
- W4241279432 (2008) « Modeling Solar Radiation at the Earth’s Surface »
- W2098488809 (2000) « A generic model of forest canopy conductance dependent on climate, soil water availability and leaf area index »

## Sources

- prob-ce2e2ba36f
- controle-ee89448e5e36ebe0dbe592982876c8fb
