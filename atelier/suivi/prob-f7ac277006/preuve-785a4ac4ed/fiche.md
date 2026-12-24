Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## coeur2-193 — stochastic differential games × counterfactual regret minimization

**Verdict : variante étroite neuve**

### Ce que j'ai trouvé
Le champ large — faire apprendre une stratégie d'enchère sans connaître les coûts des
concurrents, et mesurer le regret — est établi en électricité. Le mot du métier est
**« no-regret learning »** / **« learning in repeated auctions »**. La méthode précise du poker
(CFR, et sa version profonde) n'y apparaît pas.

1. « Learning to Bid in Forward Electricity Markets Using a No-Regret Algorithm », Abate et al.,
   2024, arXiv:2404.03314 — https://arxiv.org/abs/2404.03314 — lève l'hypothèse que les
   enchérisseurs connaissent les offres rivales.
2. « No-Regret Learning from Partially Observed Data in Repeated Auctions », Karaca et al., 2019,
   arXiv:1912.09905 — https://arxiv.org/abs/1912.09905 — observation partielle, cas d'étude sur
   des modèles réalistes de marché électrique.
3. « Market Power and Platform Design in Decentralized Electricity Trading », Eschenbaum &
   Greber, 2026-03, arXiv:2603.19988 — https://arxiv.org/abs/2603.19988 — mesure un regret de
   déviation unilatérale et identifie la rétention de décharge en soirée par les détenteurs de
   batteries : c'est très exactement l'usage « repérer celui qui retient » proposé par la piste,
   mais par un autre chemin que le CFR.
4. « Computational Performance of Deep Reinforcement Learning to find Nash Equilibria »,
   Graf et al., 2021, arXiv:2104.12895 — https://arxiv.org/abs/2104.12895 — apprentissage profond
   pour trouver les équilibres d'enchères à prix uniforme.

### Requêtes exactes
- `counterfactual regret minimization electricity market bidding imperfect information`
- `poker AI deep counterfactual regret minimization applied energy trading auction strategic withholding detection`

### Question réécrite
à rejeter en l'état. L'usage visé — repérer un producteur qui retient sa production par l'écart
entre ses offres et une stratégie calculée — est déjà fait en 2026 avec une mesure de regret,
sans passer par la méthode du poker. Ce qui reste n'est qu'un changement d'algorithme.

### Ce que je n'ai pas pu vérifier
Je n'ai pas lu la section « méthode » du texte d'Eschenbaum & Greber : je ne sais pas si leur
calcul d'équilibre emploie déjà du CFR, auquel cas la piste serait entièrement prise. C'est le
point à vérifier en premier. Deux recherches seulement sur cette piste.


