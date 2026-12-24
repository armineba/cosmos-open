Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## coeur2-169 — fusion de capteurs pour un prix de référence

- **Verdict : `champ connu`** — nom du métier : **modèle espace-état du prix efficient**
  (*state-space / Kalman filtering of the latent efficient price*), avec la non-synchronicité
  traitée comme des **données manquantes**.

**Ce que j'ai trouvé.** C'est exactement le mécanisme proposé par la piste, et il est publié depuis
vingt ans, en finance, avec le filtre de Kalman.

1. *Modelling Round-the-Clock Price Discovery for Cross-Listed Stocks Using State Space Methods*
   (2007), Menkveld, Koopman, Lucas, *Journal of Business and Economic Statistics* 25(2), p. 213–225
   — https://research.vu.nl/en/publications/modelling-round-the-clock-price-discovery-for-cross-listed-stocks/
   Un même titre coté sur plusieurs places, un prix efficient caché, du bruit de microstructure, des
   heures d'ouverture décalées, le tout estimé au filtre de Kalman. C'est mot pour mot la piste.
2. *Missing in Asynchronicity: A Kalman-EM Approach for Multivariate Realized Covariance Estimation*
   (2015), Corsi, Peluso, Audrino, *Journal of Applied Econometrics* 30(3), p. 377–397 —
   doi:10.1002/jae.2378. Le filtre de Kalman avec données manquantes reconstruit les prix latents
   synchronisés.
3. *A Score-Driven Conditional Correlation Model for Noisy and Asynchronous Data* (2018) —
   arXiv:1803.04894. Même traitement, variances qui bougent dans le temps.

Il reste une seule chose, étroite : personne ne semble l'avoir fait sur l'**électricité
infrajournalière** de deux pays voisins. Les travaux récents sur ce marché utilisent le carnet
d'ordres et l'apprentissage profond (*OrderFusion*, arXiv:2502.06830) ou prennent les marchés voisins
comme simples variables explicatives (arXiv:2507.13250), pas comme capteurs d'un même prix caché.
Et le détour par la robotique n'apporte rien : la finance a déjà le même outil.

**Requêtes exactes.**
- `state space Kalman filter efficient price estimation asynchronous trading multiple markets microstructure noise`
- `out-of-sequence measurement delayed asynchronous sensor fusion applied to financial market price estimation`
- `intraday electricity price neighbouring market areas Kalman filter fusion reference price estimation cross-border`

**Question réécrite.** Pour le courant vendu dans la journée entre deux pays voisins, un prix de
référence calculé en combinant les deux marchés est-il plus stable que le dernier prix échangé ?
(Le détour par la robotique est à abandonner : l'outil existe déjà en finance.)

**Ce que je n'ai pas pu vérifier.** Je n'ai pas cherché systématiquement dans la littérature de
l'énergie — il est très possible qu'un article d'*Energy Economics* ou d'*Applied Energy* ait déjà
appliqué un modèle espace-état aux prix infrajournaliers de deux zones. Une seule requête a porté sur
ce point précis. Le document de l'université d'Aalborg trouvé au passage mentionne un filtre de
Kalman et deux zones de marché ; je n'ai pas vérifié ce qu'il en fait.


