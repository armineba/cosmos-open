# Prix de référence infrajournalier obtenu en combinant deux marchés voisins

- format : 1
- identifiant : controle-04062eb8acd2b3902707edecf0205fed
- problématique : prob-962cc918ab
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-b13f4adede4daaec800dc8b46f1704aa

## Sources interrogées

Moteur de recherche généraliste, dont une seule requête sur le point précis de l'électricité infrajournalière (22/12/2026) ; arXiv ; dépôt research.vu.nl. La littérature de l'énergie (Energy Economics, Applied Energy) n'a pas été fouillée systématiquement. Aucun accès payant.

## Requêtes

- state space Kalman filter efficient price estimation asynchronous trading multiple markets microstructure noise
- out-of-sequence measurement delayed asynchronous sensor fusion applied to financial market price estimation
- intraday electricity price neighbouring market areas Kalman filter fusion reference price estimation cross-border

## Trouvé

- Champ connu, nom du métier : modèle espace-état du prix efficient (« state-space / Kalman filtering of the latent efficient price »), avec la non-synchronicité traitée comme des « données manquantes ». C'est exactement le mécanisme proposé par la piste, et il est publié depuis vingt ans, en finance, avec le filtre de Kalman.
- Modelling Round-the-Clock Price Discovery for Cross-Listed Stocks Using State Space Methods (2007), Menkveld, Koopman, Lucas, Journal of Business and Economic Statistics 25(2), p. 213–225, https://research.vu.nl/en/publications/modelling-round-the-clock-price-discovery-for-cross-listed-stocks/ : un même titre coté sur plusieurs places, un prix efficient caché, du bruit de microstructure, des heures d'ouverture décalées, le tout estimé au filtre de Kalman — c'est mot pour mot la piste.
- Missing in Asynchronicity: A Kalman-EM Approach for Multivariate Realized Covariance Estimation (2015), Corsi, Peluso, Audrino, Journal of Applied Econometrics 30(3), p. 377–397, doi:10.1002/jae.2378 : le filtre de Kalman avec données manquantes reconstruit les prix latents synchronisés.
- A Score-Driven Conditional Correlation Model for Noisy and Asynchronous Data (2018), arXiv:1803.04894 : même traitement, variances qui bougent dans le temps.
- Les travaux récents sur le marché infrajournalier utilisent le carnet d'ordres et l'apprentissage profond (OrderFusion, arXiv:2502.06830) ou prennent les marchés voisins comme simples variables explicatives (arXiv:2507.13250), pas comme capteurs d'un même prix caché.

## Ce qui reste neuf

Pour le courant vendu dans la journée entre deux pays voisins, un prix de référence calculé en combinant les deux marchés est-il plus stable que le dernier prix échangé ? Le détour par la robotique n'apporte rien : l'outil existe déjà en finance. Il reste une seule chose, étroite : personne ne semble l'avoir fait sur l'électricité infrajournalière de deux pays voisins.

## Limites

La littérature de l'énergie n'a pas été cherchée systématiquement : il est très possible qu'un article d'Energy Economics ou d'Applied Energy ait déjà appliqué un modèle espace-état aux prix infrajournaliers de deux zones, et une seule requête a porté sur ce point précis. Le document de l'université d'Aalborg trouvé au passage mentionne un filtre de Kalman et deux zones de marché ; ce qu'il en fait n'a pas été vérifié. Premier regard : trois requêtes, titres et résumés seulement. Ce n'est pas un contrôle de nouveauté complet.
