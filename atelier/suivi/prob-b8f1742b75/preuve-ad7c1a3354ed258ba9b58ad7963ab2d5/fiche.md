Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## Martingale method × model calibration

**Verdict : déjà fait dans sa forme large ; une variante étroite reste à contrôler.**

### Ce que j'ai trouvé
La question large — « plusieurs réglages ajustent aussi bien, que faire ? » — est connue en
finance sous le nom **« calibration risk »** / **« model risk »**, et en hydrologie sous le nom
**« equifinality »** avec sa méthode **GLUE**. Les deux vocabulaires existent ; ils ne se
rencontrent pas dans ce que j'ai lu.

1. Feng et al., « Quantifying the Model Risk Inherent in the Calibration and Recalibration of
   Option Pricing Models », 2018, arXiv:1810.09112 — https://arxiv.org/abs/1810.09112
2. « Calibration risk for asset price models » (cadre de régression ; le résumé conclut qu'un bon
   ajustement en échantillon n'empêche pas un risque de calibration important), *Journal of
   Computational Finance* — https://www.risk.net/node/2160492
3. Côté énergie, l'équifinalité a déjà servi : une étude d'Utrecht a appliqué une calibration de
   type GLUE au module de demande du modèle énergétique mondial TIMER 2.0 —
   https://dspace.library.uu.nl/handle/1874/43983
4. Le mot du métier hydrologue, pour mémoire : « Generalised likelihood uncertainty estimation »
   — https://en.wikipedia.org/wiki/Generalised_likelihood_uncertainty_estimation

Aucune des deux recherches n'a trouvé GLUE ni « equifinality » appliqués à un modèle de prix de
l'électricité, ni à une fourchette de prix d'option ou de valorisation de stockage.

### Requêtes exactes
- `equifinality GLUE hydrology parameter uncertainty applied option pricing calibration finance`
- `"equifinality" OR "generalized likelihood uncertainty estimation" electricity price model calibration parameter set ensemble pricing bounds`

### Question réécrite
Si l'on garde tous les réglages qui collent aux prix passés de l'électricité au lieu d'en choisir
un, obtient-on une fourchette de valeur assez serrée pour décider de la taille d'une position ?

### Ce que je n'ai pas pu vérifier
Deux recherches seulement, et « model calibration » est un mot-clé si général que l'absence est
faible. Je n'ai pas cherché les termes bayésiens voisins (« posterior parameter uncertainty »,
« Bayesian model averaging » en valorisation d'options), qui pourraient couvrir l'idée sans le
mot « equifinality » — c'est le risque principal sur ce verdict. Le titre exact et l'année de
l'étude d'Utrecht ne sont pas vérifiés.


