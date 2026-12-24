Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## ef-35 — optimal stopping × integral reinforcement learning

**Verdict : `champ connu`**

**Ce que j'ai trouvé.** La question telle qu'elle est écrite — une méthode qui apprend la
bonne décision d'arrêt sans connaître les règles du système — est un champ actif, et
chacune de ses deux applications aussi. Le métier dit **« continuous-time reinforcement
learning for optimal stopping »**, et pour la famille visée **« integral reinforcement
learning (IRL) »**, sous-famille de l'**« adaptive/approximate dynamic programming »**.

- *Learning to Optimally Stop Diffusion Processes, with Financial Applications* (2026),
  Management Science, DOI 10.1287/mnsc.2024.07614 (aussi arXiv:2408.09242) : arrêt optimal
  avec dynamique inconnue, pénalisation de l'inéquation variationnelle, put américain à
  horizon fini.
- *Solving the optimal stopping problem with reinforcement learning: an application in
  financial option exercise* (2022), IJCNN, DOI 10.1109/ijcnn55064.2022.9892333
- *Solving optimal stopping problems with Deep Q-Learning* (2021), arXiv:2101.09682 —
  https://arxiv.org/abs/2101.09682
- Côté énergie, décider quand charger ou décharger un stockage **sans modèle de prix** est
  déjà fait en apprentissage par renforcement sans modèle : *An application of
  reinforcement learning to residential energy storage under real-time pricing* (2021),
  arXiv:2111.11367 — https://arxiv.org/abs/2111.11367
- Et la frontière libre d'une option réelle s'apprend déjà : *Entropy-regularized
  reinforcement learning for real option models* (2026), arXiv:2602.15643 (titre lu dans le
  résultat de recherche, à confirmer) — convergence de la frontière apprise vers le seuil
  d'arrêt classique.

Ce qui manque n'est pas une question, c'est une étiquette : la famille nommée « integral »
n'apparaît pas appliquée à l'arrêt optimal ni au stockage (ma recherche la trouve appliquée
au réglage de fréquence d'un micro-réseau, Frontiers in Energy Research 2024,
DOI 10.3389/fenrg.2024.1464722, et aux systèmes multi-agents). Choisir un autre nom de
méthode dans la même famille ne fait pas une problématique.

**Requêtes exactes.**
1. `reinforcement learning optimal stopping American option pricing model-free`
2. `integral reinforcement learning optimal stopping variational inequality free boundary HJB`
3. `reinforcement learning real option exercise energy storage demand response without price model`
4. `integral reinforcement learning partially unknown dynamics energy storage scheduling application`

**Question réécrite : à rejeter.** Ce qui reste n'est pas une question de recherche mais un
choix d'outil à l'intérieur d'une famille déjà appliquée.

**Ce que je n'ai pas pu vérifier.** Le titre et l'année d'arXiv:2602.15643 viennent du
résumé du moteur, non d'une page ouverte. Je n'ai pas interrogé IEEE Xplore (payant) ni
Google Scholar, où la littérature IRL de l'automatique est la plus dense : il reste possible
qu'un article IRL-stockage existe derrière un péage.


