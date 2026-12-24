# Équifinalité et GLUE pour la calibration d'un modèle de prix de l'électricité

- format : 1
- identifiant : controle-94a2ea99e2
- problématique : prob-b8f1742b75
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-e89a6264a3

## Sources interrogées

Moteur de recherche web généraliste, deux requêtes seulement (22/12/2026) ; arXiv ; OpenAlex (base ouverte, sans compte ni clé) ; risk.net ; dépôt dspace.library.uu.nl ; Wikipédia. Termes bayésiens voisins (« posterior parameter uncertainty », « Bayesian model averaging ») : non cherchés.

## Requêtes

- equifinality GLUE hydrology parameter uncertainty applied option pricing calibration finance
- "equifinality" OR "generalized likelihood uncertainty estimation" electricity price model calibration parameter set ensemble pricing bounds

## Trouvé

- La question large
- « plusieurs réglages ajustent aussi bien, que faire ? » — est connue en finance sous le nom « calibration risk » / « model risk », et en hydrologie sous le nom « equifinality » avec sa méthode GLUE. Les deux vocabulaires existent ; ils ne se rencontrent pas dans ce qui a été lu.
- Feng et al., « Quantifying the Model Risk Inherent in the Calibration and Recalibration of Option Pricing Models », 2018, arXiv:1810.09112, https://arxiv.org/abs/1810.09112 : le risque de calibration est déjà chiffré en finance.
- « Calibration risk for asset price models » (cadre de régression ; le résumé conclut qu'un bon ajustement en échantillon n'empêche pas un risque de calibration important), Journal of Computational Finance, https://www.risk.net/node/2160492 (année inconnue).
- Côté énergie, l'équifinalité a déjà servi : une étude d'Utrecht a appliqué une calibration de type GLUE au module de demande du modèle énergétique mondial TIMER 2.0, https://dspace.library.uu.nl/handle/1874/43983 (titre exact et année non vérifiés).
- Le mot du métier hydrologue, pour mémoire : « Generalised likelihood uncertainty estimation », https://en.wikipedia.org/wiki/Generalised_likelihood_uncertainty_estimation.

## Ce qui reste neuf

Si l'on garde tous les réglages qui collent aux prix passés de l'électricité au lieu d'en choisir un, obtient-on une fourchette de valeur assez serrée pour décider de la taille d'une position ? Aucune des deux recherches n'a trouvé GLUE ni « equifinality » appliqués à un modèle de prix de l'électricité, ni à une fourchette de prix d'option ou de valorisation de stockage.

## Limites

Deux recherches seulement, et « model calibration » est un mot-clé si général que l'absence est faible. Les termes bayésiens voisins (« posterior parameter uncertainty », « Bayesian model averaging » en valorisation d'options), qui pourraient couvrir l'idée sans le mot « equifinality », n'ont pas été cherchés : c'est le risque principal sur ce verdict. Le titre exact et l'année de l'étude d'Utrecht ne sont pas vérifiés. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.
