# Apprentissage par renforcement intégral pour une décision d'arrêt optimal

- format : 1
- identifiant : controle-c8524f5e52
- problématique : prob-23975f0366
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-1ef03efeb3

## Sources interrogées

Moteur de recherche web généraliste (22/12/2026) ; API OpenAlex, interrogée directement, gratuite, sans compte ni clé (22/12/2026) ; arXiv. IEEE Xplore : non interrogé, payant. Google Scholar : non interrogé.

## Requêtes

- reinforcement learning optimal stopping American option pricing model-free
- integral reinforcement learning optimal stopping variational inequality free boundary HJB
- reinforcement learning real option exercise energy storage demand response without price model
- integral reinforcement learning partially unknown dynamics energy storage scheduling application

## Trouvé

- La question telle qu'elle est écrite — une méthode qui apprend la bonne décision d'arrêt sans connaître les règles du système — est un champ actif. Le métier dit « continuous-time reinforcement learning for optimal stopping », et pour la famille visée « integral reinforcement learning (IRL) », sous-famille de l'« adaptive/approximate dynamic programming ».
- Learning to Optimally Stop Diffusion Processes, with Financial Applications (2026), Management Science, DOI 10.1287/mnsc.2024.07614 (aussi arXiv:2408.09242) : arrêt optimal avec dynamique inconnue, pénalisation de l'inéquation variationnelle, put américain à horizon fini.
- Solving the optimal stopping problem with reinforcement learning: an application in financial option exercise (2022), IJCNN, DOI 10.1109/ijcnn55064.2022.9892333.
- Solving optimal stopping problems with Deep Q-Learning (2021), arXiv:2101.09682, https://arxiv.org/abs/2101.09682.
- An application of reinforcement learning to residential energy storage under real-time pricing (2021), arXiv:2111.11367, https://arxiv.org/abs/2111.11367 : décider quand charger ou décharger un stockage sans modèle de prix est déjà fait.
- Entropy-regularized reinforcement learning for real option models (2026), arXiv:2602.15643 (titre lu dans le résultat de recherche, à confirmer) : convergence de la frontière apprise vers le seuil d'arrêt classique, donc la frontière libre d'une option réelle s'apprend déjà.
- La famille « integral » elle-même est trouvée appliquée au réglage de fréquence d'un micro-réseau, Frontiers in Energy Research 2024, DOI 10.3389/fenrg.2024.1464722, et aux systèmes multi-agents.

## Ce qui reste neuf

rien : la question large est déjà traitée — ce qui reste n'est pas une question de recherche mais un choix d'outil à l'intérieur d'une famille déjà appliquée. La famille nommée « integral » n'apparaît pas appliquée à l'arrêt optimal ni au stockage, mais choisir un autre nom de méthode dans la même famille ne fait pas une problématique : ce qui manque n'est pas une question, c'est une étiquette.

## Limites

Le titre et l'année d'arXiv:2602.15643 viennent du résumé du moteur, non d'une page ouverte. IEEE Xplore (payant) et Google Scholar, où la littérature IRL de l'automatique est la plus dense, n'ont pas été interrogés : il reste possible qu'un article IRL-stockage existe derrière un péage. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.
