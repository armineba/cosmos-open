# Reconnaître tôt un pic de prix qui va durer, à la façon des astronomes

- format : 1
- identifiant : prob-ddec5d5230
- cible A : power system transients [K1332125]
- source B : vera c. rubin observatory [K1808928]
- intermédiaires : transient classification [K1741250] ; transient detection [K1741284]
- publications communes : 0
- attendues au hasard : 0,0089
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-1797d566ff

État du moment et tentatives : voir [la liste](README.md).

## Question

Les astronomes savent classer un événement rare avec très peu d'exemples et très peu de points de mesure ; leur façon de faire dit-elle, dès les premières minutes, lesquels des débuts de pic de prix vont durer ?

## Question in English

Astronomers can classify a rare event from very few examples and very few data points; does their method tell, within the first minutes, which beginning price spikes will last?

## Pourquoi

Même tâche : reconnaître la nature d'un événement bref dès ses premiers points, dans un flux trop gros pour être lu, et décider lequel mérite d'être suivi.

## Déjà connu

La forme large de cette question est déjà traitée : voir [la page large](../deja-faits/prob-1797d566ff.md). Cette piste laisse de côté les pannes. Elle garde les seuls débuts de pic de prix, classés avec très peu d'exemples et très peu de points de mesure. Ce cas reste à contrôler.

Les deux bouts sont des champs établis : « alert brokers » et classement précoce des transitoires en astronomie, détection et classement d'événements en temps réel sur les données de phaseurs côté réseau. Référence la plus proche : Narayan et al., « Machine Learning-based Brokers for Real-time Classification of the LSST Alert Stream », 2018 — https://arxiv.org/pdf/1801.07323

Ce qui n'est pas apparu dans ces recherches : le classement précoce à très peu d'exemples, appliqué aux débuts de pics de prix.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,0089 attendue au hasard (2 966 publications pour A, 942 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : transitoires et qualité du courant, stabilité, synchrophaseurs, décharges partielles, localisation de défaut, marché et pics de prix × observatoire Rubin, astronomie temporelle, classement de courbes de lumière : 0 publication commune, pour 187 543 et 29 057 (18 attendues au hasard).
- Ponts : transient classification (43 publications avec A, 21 avec B) ; transient detection (31 publications avec A, 24 avec B).

## Réserve

Transfert de méthode, sans cause commune ; peu de pics pour apprendre, et la littérature des exploitants est en grande partie dans des actes payants.

## Comment tester

inconnu

## À lire

- « Machine Learning-based Brokers for Real-time Classification of the LSST Alert Stream » (2018), https://arxiv.org/pdf/1801.07323
- W2055904311 (2010) « Study of a new method for power system transients classification based on wavelet entropy and neural network »
- W2086486838 (1994) « Wavelets and power system transients: feature detection and classification »
- W3048107446 (2021) « The Automatic Learning for the Rapid Classification of Events (ALeRCE) Alert Broker »
- W4379230931 (2023) « Identifying Tidal Disruption Events with an Expansion of the FLEET Machine-learning Algorithm »

## Sources

- prob-1797d566ff
- controle-9f7b45f6df60aa9175225c2fecbb3eb4
