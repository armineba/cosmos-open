# La courbe de force des puits de pétrole, sur une pompe de village

- format : 1
- identifiant : prob-6abf0320d9
- cible A : water lifting [K1835752]
- source B : sucker rod pump [K1646837]
- intermédiaires : well pumps [K1844703] ; reciprocating pumps [K1415101]
- publications communes : 0
- attendues au hasard : 0,0025
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

La courbe force-déplacement, qui dit au pétrole quelle pièce lâche, reste-t-elle lisible sur une pompe de village actionnée à la main, et annonce-t-elle la panne plus tôt que les capteurs de vibration déjà posés ?

## Question in English

Does the force-displacement curve, which tells oil engineers which part is failing, stay readable on a hand-operated village pump, and does it warn earlier than the vibration sensors already deployed?

## Pourquoi

C'est la même machine : un piston tiré par une tige au fond d'un puits. Le pétrole a des décennies de courbes de force classées par panne (clapet qui fuit, tige cassée, niveau trop bas).

## Déjà connu

Prévoir la panne d'une pompe à main est déjà un champ, « smart handpumps » : capteurs de vibration sur le bras, trois jeux de données en accès libre, cinq classifieurs embarqués jugés bons prédicteurs (thèse, University of Oxford, 2020, DOI 10.5287/ora-zvanxo7a0). Référence la plus proche : thèse University of Oxford, 2020 — https://ora.ox.ac.uk/objects/uuid:ecf515a7-92d6-4511-ad4f-26868ed5a9e4

Ce qui n'est pas apparu dans ces recherches : les courbes de force étiquetées par panne du pétrole ne sont pas employées : il faut désormais faire mieux que les capteurs posés, pas combler un vide.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet.
- Variantes de mots contrôlées dans la carte : pompes à main, eau rurale, pompage solaire × pompes à tiges, courbe de force, pompage artificiel : 2 publications communes (0,7 attendue au hasard), aucune sur ce sujet.
- Pont : well pumps (5 publications avec A, 8 avec B).
- Pont : reciprocating pumps (7 publications avec A, 7 avec B).

## Réserve

Le geste d'une personne est irrégulier, un moteur ne l'est pas : la courbe peut être illisible.

## Comment tester

Des mesures publiques d'usage et de vibration de pompes à main existent (jeux de données de 2018, 2020 et 2021 dans la base). Renoncer si la force ne se déduit pas de ces mesures.

## À lire

- W2015987536 (1931) « Modern Methods of Raising Water from Underground Sources »
- W4255793349 (1901) « Very Simple Machine for Raising Water from a Well or Reservoir to a Considerable Height »
- W2073890167 (2007) « Increase in the operating reliability of a well sucker-rod pump »
- W2763953696 (2013) « Применение гидравлического привода штангового скважинного насоса с инерционным уравновешиванием »

## Sources

- Projet COSMOS, questions resserrées du 2026-12-22, piste eau-152 (hors dépôt)
