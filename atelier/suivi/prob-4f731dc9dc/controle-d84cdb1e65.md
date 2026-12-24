# Compter les pics de prix par épisode météo, comme les vagues par tempête

- format : 1
- identifiant : controle-d84cdb1e65
- problématique : prob-4f731dc9dc
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-0e4e9211c0

## Sources interrogées

Moteur de recherche général (22/12/2026) ; Crossref, pour les titres et DOI exacts ; arXiv ; econpapers.repec.org. OpenAlex : a refusé toutes les requêtes (HTTP 429, quota de l'adresse IP épuisé, Retry-After ≈ 11 h). Google Scholar : non interrogé, refuse les robots.

## Requêtes

- extreme value theory electricity price spikes declustering peaks over threshold
- covariate-dependent generalized Pareto electricity price extremes wind regime weather conditioned tail risk
- storm-based declustering directional extreme value analysis significant wave height covariate

## Trouvé

- La question large est un champ établi des deux côtés, et les deux étapes à transposer existent déjà, séparément, dans la littérature des prix.
- Byström, « Using extreme value theory to measure value-at-risk for daily electricity spot prices », 2005, DOI 10.1016/j.ijforecast.2005.10.002 : la théorie des valeurs extrêmes est entrée depuis longtemps dans les prix de l'électricité.
- Herrera & González, International Journal of Forecasting 30(3), 2014, p. 477-490, https://econpapers.repec.org/RePEc:eee:intfor:v:30:y:2014:i:3:p:477-490 (titre non relevé dans la fiche) : modèle des durées entre dépassements, ACD-POT et Hawkes-POT — le regroupement temporel des pics est déjà traité.
- Ewans & Jonathan, « The Effect of Directionality on Northern North Sea Extreme Wave Design Criteria », 2008, DOI 10.1115/1.2960859 : c'est de là que viennent les deux étapes, découper le signal en tempêtes puis faire dépendre la loi de la direction.
- « covXtreme: MATLAB software for non-stationary penalised piecewise constant marginal and conditional extreme value models », 2023, https://arxiv.org/pdf/2309.17295 : l'outil tout prêt, avec covariable directionnelle.
- « Modeling the Duration of Electricity Price Spikes Using Survival Analysis », Energies, 2025, DOI 10.3390/en18195255.

## Ce qui reste neuf

Si l'on compte les pics de prix par épisode de météo plutôt que par jour, et que l'on sépare les épisodes selon d'où vient le vent, obtient-on une mesure du risque extrême qui tient mieux d'une année sur l'autre ? Personne, dans ce qui a été vu, ne prend l'épisode météo lui-même comme unité de regroupement (à la place de la fenêtre de temps fixe), ni le régime de vent comme la direction des océanographes : la méthode est prête, l'application précise manque. La fiche qualifie elle-même cette variante de mince.

## Limites

L'article de Herrera & González n'est accessible qu'en notice (texte payant chez l'éditeur) ; il n'a pas été possible de confirmer qu'aucun travail récent ne fait déjà exactement ce découpage, la recherche par mots-clés étant mauvaise pour ce genre de détail de méthode ; OpenAlex a refusé toutes les requêtes (HTTP 429) et Google Scholar n'a pas été interrogé. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.
