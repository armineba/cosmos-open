# Une période sans vent finira-t-elle demain, sachant son âge ?

- format : 1
- identifiant : prob-e4b3e9e4d9
- cible A : wind speed distribution [K1853814]
- source B : time-to-event data [K1719732]
- intermédiaires : weibull distribution [K1842866] ; maximum likelihood estimation [K1020616]
- publications communes : 0
- attendues au hasard : 0,07
- citations entre A et B : 57
- tri : 1
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-444a8d79f0

État du moment et tentatives : voir [la liste](README.md).

## Question

Sachant depuis combien de temps une période sans vent dure déjà, et quel temps il fait, peut-on dire mieux qu'une prévision heure par heure si elle finira dans les vingt-quatre heures ?

## Question in English

Given how long a wind lull has already lasted and the weather at hand, can we say better than an hour-by-hour forecast whether it will end within twenty-four hours?

## Pourquoi

L'analyse de survie répond à « combien de temps cela va-t-il encore durer ? » en tenant compte de l'âge atteint et de facteurs qui changent en route. L'éolien calcule des durées, mais pas cette chance de finir sachant l'âge.

## Déjà connu

Le champ a son nom, « Dunkelflaute » (en anglais « energy drought », « wind drought »), et il mesure déjà fréquence, durée, période de retour et seuils (arXiv:2402.06758, 2024 ; arXiv:2410.00244). Référence la plus proche : arXiv:2402.06758, 2024 — https://arxiv.org/abs/2402.06758

Ce qui n'est pas apparu dans ces recherches : la durée restante conditionnée à l'âge déjà atteint — le taux de sortie — n'est pas ce que ces travaux calculent.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,07 attendue au hasard (4 374 publications pour A, 5 023 pour B).
- Citations entre les deux bouts : 57.
- Variantes de mots contrôlées : vitesse et ressource du vent, prévision éolienne, pics et prévision de prix × analyse de survie, modèle de Cox, données censurées, événements répétés, risques concurrents : 7 publications communes au lieu de 8 attendues au hasard ; aucune ne porte sur la durée des périodes sans vent.
- Ponts : weibull distribution (1360 publications avec A, 354 avec B) ; maximum likelihood estimation (206 publications avec A, 974 avec B).

## Réserve

Vérifié sur des titres et des résumés seulement : un de ces articles conditionne peut-être déjà sur l'âge dans sa méthode. Les deux bouts se citent (57).

## Comment tester

inconnu

## À lire

- W1964342496 (2000) « Modern estimation of the parameters of the Weibull wind speed distribution for wind energy analysis »
- W1835720201 (2008) « A review of wind speed probability distributions used in wind energy analysis »
- W1496753898 (1999) « Theory & Methods: Generalized exponential distributions »
- W2010620229 (2011) « A generalized Lindley distribution »

## Sources

- prob-444a8d79f0
- controle-598753ecbf
- Projet COSMOS, questions resserrées du 2026-12-22, piste coeur1-99 (hors dépôt)
