# Prédiction conforme pour dimensionner la réserve d'exploitation

- format : 1
- identifiant : controle-f2f2a1de89
- problématique : prob-1c7e1deb2d
- agent : liens-reels
- date : 2026-12-22
- verdict : en cours ailleurs
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-b7cef66170

## Sources interrogées

Moteur de recherche web généraliste (22/12/2026) ; arXiv, y compris son interface ouverte pour vérifier les titres par identifiant ; OpenAlex (base ouverte, sans compte ni clé). Publications de gestionnaires de réseau (RTE, ENTSO-E, NERC) : rien trouvé venant d'eux.

## Requêtes

- conformal prediction operating reserve sizing power system
- Kath Ziel conformal prediction intervals day-ahead intraday electricity price forecasting
- (vérification des titres) interrogation de l'interface ouverte d'arXiv sur les identifiants 2604.05167, 2610.16075, 2608.08217, 2404.03314, 2510.03209, 1912.09905

## Trouvé

- La réserve écrite dans la piste a été écrite trop prudemment : ce n'est pas « le prochain lien évident », c'est un lien en cours de publication cette année. Trois préprints de 2026 font exactement cela, dont un qui recale la réserve au jour le jour sur les erreurs récentes — c'est-à-dire l'hypothèse mot pour mot.
- « Adaptive Calibration of Day-Ahead Flexibility Reserve Requirements Under Distribution Shift », Costilla-Enriquez et al., 2026-10, arXiv:2610.16075, https://arxiv.org/abs/2610.16075 : le recalage au jour le jour est l'hypothèse de la piste.
- « Source-Agnostic Sizing of Flexibility Reserves », Costilla-Enriquez et al., 2026-08, arXiv:2608.08217, https://arxiv.org/abs/2608.08217 : relie les quantiles d'erreur de prévision au dimensionnement de la réserve, avec un taux de défaut choisi par l'opérateur.
- « End-to-End Learning of Correlated Operating Reserve Requirements in Security-Constrained Economic Dispatch », Shen et al., 2026-04, arXiv:2604.05167, https://arxiv.org/abs/2604.05167 : utilise une calibration conforme par découpage pour fixer le rayon de l'ensemble.
- En amont, la méthode est entrée dans les marchés électriques dès 2020 : Kath & Ziel, « Conformal prediction interval estimation and applications to day-ahead and intraday power markets », International Journal of Forecasting, doi:10.1016/j.ijforecast.2020.09.006.

## Ce qui reste neuf

Quand la réserve calculée par cette méthode s'écarte de celle que l'opérateur a retenue, le prix de la réserve monte-t-il le lendemain ? C'est le seul morceau qui reste : la partie « dimensionner la réserve » est prise, la partie « l'écart entre les deux annonce le prix » n'apparaît dans aucun des titres ni résumés lus.

## Limites

Ce sont des préprints : il n'a pas été vérifié qu'ils sont relus par des pairs, et les trois n'ont été lus qu'en titre et résumé. Rien n'a été trouvé venant d'un gestionnaire de réseau lui-même (RTE, ENTSO-E, NERC), qui publie souvent hors des bases de recherche : d'où un refus de conclure que « personne chez les opérateurs ne le fait ». premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.
