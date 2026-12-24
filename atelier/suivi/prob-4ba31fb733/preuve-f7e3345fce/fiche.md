Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## ef-134 — hamilton-jacobi-bellman × multi-armed bandits

**Verdict : champ connu**

### Ce que j'ai trouvé
Le métier appelle la question large **« multi-market bidding »** (ou « joint bidding »,
« value stacking ») : répartir un même volume entre marché de la veille, intrajour, équilibrage et
réserve. C'est un champ dense et très actif, et l'outil « bandit / apprentissage sans regret » y
est déjà entré.

1. « Joint Bidding on Intraday and Frequency Containment Reserve Markets », Zhang et al., 2025,
   arXiv:2510.03209 — https://arxiv.org/abs/2510.03209 — exactement la répartition d'un volume
   entre intrajour et réserve, par apprentissage.
2. « No-Regret Learning from Partially Observed Data in Repeated Auctions », Karaca et al., 2019,
   arXiv:1912.09905 — https://arxiv.org/abs/1912.09905 — adapte des algorithmes de bandit aux
   enchères d'électricité répétées. C'est déjà le transfert de B vers A.
3. « Learning to Bid in Forward Electricity Markets Using a No-Regret Algorithm », Abate et al.,
   2024, arXiv:2404.03314 — https://arxiv.org/abs/2404.03314
4. « When Forecast Accuracy Fails: Rank Correlation and Decision Quality in Multi-Market Battery
   Storage Optimization », 2026, arXiv:2604.12082 — https://arxiv.org/abs/2604.12082 — conclut que
   le revenu vient surtout de la répartition entre marchés, pas de la qualité de prévision.

Le seul élément absent est l'indice de Gittins **nommé comme tel** : aucune des recherches n'a
trouvé « Gittins » appliqué à une répartition entre marchés (ni en électricité, ni en routage
d'ordres financiers). Mais c'est une absence de vocabulaire, pas d'idée : les algorithmes de
bandit, dont l'indice de Gittins est le cas résoluble, sont déjà là.

### Requêtes exactes
- `multi-armed bandit allocation across intraday balancing reserve electricity markets Gittins index`
- `"Gittins index" bidding trading venue allocation order routing multiple markets`
- `multi-market bidding battery storage day-ahead intraday balancing reserve optimal volume allocation learning`

### Question réécrite
à rejeter. La question large est un champ encombré et l'outil y est déjà appliqué ; il ne reste
qu'un changement de nom de méthode, pas une question.

### Ce que je n'ai pas pu vérifier
Je n'ai pas lu les méthodes du texte de Zhang et al. : je ne sais pas si leur classifieur est
formellement un bandit. Une recherche sur « Whittle index » (le cousin de Gittins pour les
problèmes avec contrainte) appliqué aux marchés de l'électricité n'a pas été faite et pourrait
fermer le dernier interstice.


