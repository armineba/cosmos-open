# La date où un électricien publie ses émissions

- format : 1
- identifiant : prob-0eb9aca618
- cible A : earnings announcements [K491856]
- source B : carbon emission disclosure [K234367]
- intermédiaires : voluntary disclosure [K1827110] ; corporate disclosure [K366720]
- publications communes : 0
- attendues au hasard : 0,046
- citations entre A et B : 24
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Une entreprise choisit souvent le moment où elle annonce une mauvaise nouvelle. La date à laquelle un électricien publie ses émissions annonce-t-elle qu'il va devoir acheter des quotas de CO2 ?

## Question in English

Companies often choose when to release bad news. Does the date on which a power producer publishes its emissions signal a coming need to buy CO2 allowances?

## Pourquoi

Même question des deux côtés : quand une entreprise choisit de publier une mauvaise nouvelle. La date de publication des émissions n'est presque pas étudiée.

Hypothèse du lecteur, écrite avant tout essai : la date choisie par un électricien pour publier ses émissions annoncerait un besoin de quotas de CO2.

## Déjà connu

4 publications communes avec des mots voisins, citées une fois au plus. La date de publication des émissions n'est presque pas étudiée. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,046 attendue au hasard (7 232 publications pour A, 1 967 pour B).
- Citations entre les deux bouts : 24.
- Variantes de mots contrôlées : annonces de résultats × publication carbone, publication environnementale : 4 publications communes (au plus 1 citation), pour 10 462 et 25 917.
- Attendues au hasard pour ces variantes : 0,87 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,87 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : voluntary disclosure (200 publications avec A, 120 avec B) ; corporate disclosure (176 publications avec A, 183 avec B).

## Réserve

Les deux bouts sont en finance d'entreprise : loin du négoce quotidien.

## Comment tester

inconnu

## À lire

- W2094863662 (1994) « Why Firms Voluntarily Disclose Bad News »
- W2169400219 (2005) « Does disclosure deter or trigger litigation? »
- W2083107340 (2013) « An analysis of Australian company carbon emission disclosures »
- W2797541662 (2018) « The effect of corporate governance on carbon emission disclosures »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_ef_relues.json`, rang 41 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »
