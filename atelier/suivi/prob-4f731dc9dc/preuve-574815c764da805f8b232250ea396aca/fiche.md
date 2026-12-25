Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## Grosses vagues regroupées par tempête → pics de prix regroupés par épisode météo

**Verdict : déjà fait dans sa forme large ; une variante étroite reste à contrôler.**
Cette variante est mince.

La question large est un champ établi des deux côtés, et les deux étapes que la page voulait transposer
existent déjà, séparément, dans la littérature des prix.

1. Chan et Gray, « Using extreme value theory to measure value-at-risk for daily electricity spot prices »,
   International Journal of Forecasting, 2006, DOI 10.1016/j.ijforecast.2005.10.002
2. Herrera & González, *International Journal of Forecasting* 30(3), 2014, p. 477-490 —
   https://econpapers.repec.org/RePEc:eee:intfor:v:30:y:2014:i:3:p:477-490 (modèle des durées entre
   dépassements, ACD-POT et Hawkes-POT : le regroupement temporel des pics est déjà traité)
3. Ewans & Jonathan, « The Effect of Directionality on Northern North Sea Extreme Wave Design
   Criteria », 2008 — DOI 10.1115/1.2960859 (c'est de là que viennent les deux étapes : découper le
   signal en tempêtes, puis faire dépendre la loi de la direction)
4. « covXtreme: MATLAB software for non-stationary penalised piecewise constant marginal and
   conditional extreme value models », 2023 — https://arxiv.org/pdf/2309.17295 (l'outil tout prêt,
   avec covariable directionnelle)
5. « Modeling the Duration of Electricity Price Spikes Using Survival Analysis », *Energies*, 2025 —
   DOI 10.3390/en18195255

Ce qui reste : personne, dans ce que j'ai vu, ne prend l'épisode météo lui-même comme unité de
regroupement (à la place de la fenêtre de temps fixe), ni le régime de vent comme la direction des
océanographes. La méthode est prête, l'application précise manque.

Requêtes exactes :
- `extreme value theory electricity price spikes declustering peaks over threshold`
- `covariate-dependent generalized Pareto electricity price extremes wind regime weather conditioned tail risk`
- `storm-based declustering directional extreme value analysis significant wave height covariate`

Question réécrite : Si l'on compte les pics de prix par épisode de météo plutôt que par jour, et que
l'on sépare les épisodes selon d'où vient le vent, obtient-on une mesure du risque extrême qui tient
mieux d'une année sur l'autre ?

Pas pu vérifier : l'article de Herrera & González n'est accessible qu'en notice (texte payant chez
l'éditeur) ; je n'ai pas pu confirmer qu'aucun travail récent ne fait déjà exactement ce découpage, la
recherche par mots-clés étant mauvaise pour ce genre de détail de méthode.


