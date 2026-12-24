# Mesures de fuite des puces appliquées à la vie privée du compteur communicant

- format : 1
- identifiant : controle-e5593a7249
- problématique : prob-122d50ec32
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-02a000cd0c

## Sources interrogées

Moteur de recherche généraliste (22/12/2026) ; arXiv ; actes ACM (CCS). Deux brevets américains apparus dans les résultats : non lus. Aucun compte, aucun accès payant.

## Requêtes

- smart meter privacy non-intrusive load monitoring countermeasure battery appliance signature
- side-channel analysis countermeasures masking applied to smart meter load signature privacy
- guessing entropy mutual information leakage metric number of traces needed appliance recognition smart meter

## Trouvé

- Champ connu, nom du métier : « load hiding » (et, pour la famille qui s'appuie sur une batterie, « battery-based load hiding », BLH ; la famille voisine s'appelle « load shaping »). Le mot est apparu dans un titre dès la deuxième requête, sans avoir été tapé.
- Protecting Consumer Privacy from Electric Load Monitoring (2011), McLaughlin, McDaniel, Aiello, ACM CCS 2011, p. 87–98, doi:10.1145/2046707.2046720 : c'est NILL (« Non-Intrusive Load Leveling »), une batterie domestique maintient la charge vue du compteur à peu près plate — le champ a donc bien quinze ans.
- Evaluating Privacy Measures for Load Hiding (2024), arXiv:2408.06460 : compare 25 mesures de vie privée candidates et constate qu'il n'y a pas de consensus sur celle qu'il faut employer — le travail de comparer les mesures possibles est déjà fait.
- Load Shaping Based Privacy Protection in Smart Grids: An Overview (2020), Kement, arXiv:2001.06716 : la synthèse du champ.
- Privacy Preserving in Non-Intrusive Load Monitoring: A Differential Privacy Perspective (2020), arXiv:2011.06205 : l'autre famille, ajouter du bruit plutôt que filtrer par batterie.

## Ce qui reste neuf

rien : la question large est déjà traitée — l'idée d'importer les mesures de fuite des puces (entropie de devinette, nombre de relevés nécessaires avant de reconnaître un appareil) n'apparaît pas telle quelle, mais elle est presque sans objet : le champ mesure déjà la fuite par l'information mutuelle, et l'article de 2024 a déjà comparé les mesures possibles. Au mieux il resterait « combien de jours de relevés faut-il à un observateur pour reconnaître un appareil malgré une batterie ? », mais la question du bon indicateur de fuite a déjà été posée et comparée en 2024, et la réserve notait déjà qu'il n'y a pas d'usage pour le négoce : ce n'est pas assez pour une page.

## Limites

Le texte complet de l'article de 2024 n'a pas été lu : on ne sait donc pas si l'entropie de devinette figure dans ses 25 mesures. Deux brevets américains sont apparus dans les résultats ; ils n'ont pas été lus, et un brevet n'est de toute façon pas une preuve d'antériorité scientifique au sens retenu ici. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.
