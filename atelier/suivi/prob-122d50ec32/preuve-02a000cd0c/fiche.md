Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## coeur2-177 — cacher au compteur ce que font les habitants

- **Verdict : `champ connu`** — nom du métier : **load hiding** (et, pour la famille qui s'appuie sur
  une batterie, **battery-based load hiding**, BLH ; la famille voisine s'appelle **load shaping**).

**Est-ce que je l'ai trouvé seul ? Oui.** Ma première requête (vocabulaire du métier d'arrivée :
compteur, vie privée, reconnaissance d'appareils, batterie) remonte déjà tout le champ. Ma
**deuxième** requête fait apparaître le mot « load hiding » dans un titre, sans que je l'aie tapé :
*Evaluating Privacy Measures for Load Hiding*. Je ne connaissais pas la synthèse arXiv 2001.06716
avant de chercher ; je l'ai ensuite ouverte pour vérifier le mot, et son titre officiel parle de
*load shaping*. Donc la méthode tient : deux requêtes avec les mots des gens de A suffisent.

1. *Protecting Consumer Privacy from Electric Load Monitoring* (2011), McLaughlin, McDaniel, Aiello,
   ACM CCS 2011, p. 87–98 — doi:10.1145/2046707.2046720. C'est **NILL** (*Non-Intrusive Load
   Leveling*) : une batterie domestique maintient la charge vue du compteur à peu près plate. Le
   champ a donc bien quinze ans.
2. *Evaluating Privacy Measures for Load Hiding* (2024) — arXiv:2408.06460. Compare 25 mesures de
   vie privée candidates et constate qu'il n'y a pas de consensus sur celle qu'il faut employer.
3. *Load Shaping Based Privacy Protection in Smart Grids: An Overview* (2020), Kement —
   arXiv:2001.06716. La synthèse du champ.
4. *Privacy Preserving in Non-Intrusive Load Monitoring: A Differential Privacy Perspective* (2020) —
   arXiv:2011.06205. L'autre famille : ajouter du bruit plutôt que filtrer par batterie.

Et le transfert précis ? L'idée d'importer les **mesures de fuite** des puces (entropie de devinette,
nombre de relevés nécessaires avant de reconnaître un appareil) n'apparaît pas telle quelle. Mais
elle est presque sans objet : le champ mesure déjà la fuite par l'information mutuelle, et l'article
de 2024 a déjà fait le travail de comparer les mesures possibles. Il ne reste presque rien.

**Requêtes exactes.**
- `smart meter privacy non-intrusive load monitoring countermeasure battery appliance signature`
- `side-channel analysis countermeasures masking applied to smart meter load signature privacy`
- `guessing entropy mutual information leakage metric number of traces needed appliance recognition smart meter`

**Question réécrite.** à rejeter. (Au mieux, il resterait : combien de jours de relevés faut-il à un
observateur pour reconnaître un appareil malgré une batterie ? Mais la question du bon indicateur de
fuite a déjà été posée et comparée en 2024, et la réserve notait déjà qu'il n'y a pas d'usage pour le
négoce. Ce n'est pas assez pour une page.)

**Ce que je n'ai pas pu vérifier.** Je n'ai pas lu le texte complet de l'article de 2024 : je ne sais
donc pas si l'entropie de devinette figure dans ses 25 mesures. Deux brevets américains sont apparus
dans les résultats ; je ne les ai pas lus et un brevet n'est de toute façon pas une preuve
d'antériorité scientifique au sens où nous l'entendons.


